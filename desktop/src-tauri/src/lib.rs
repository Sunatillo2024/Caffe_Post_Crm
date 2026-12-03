//! CafePOS Tauri 2 shell.
//!
//! Responsibilities:
//! - spawn the Python sidecar on loopback with a random launch token;
//! - store data under `%APPDATA%\CafePOS` (macOS/Linux equivalents in dev);
//! - read the one-line handshake, wait for `/health`, then expose port+token
//!   to the frontend through the `backend_info` command;
//! - stop the sidecar cleanly when the window/app exits.

use std::fs::{self, OpenOptions};
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::mpsc;
use std::sync::Mutex;
use std::thread;
use std::time::{Duration, Instant};

use rand::{rngs::OsRng, RngCore};
use serde::Serialize;
use serde_json::Value;
use tauri::{Emitter, Manager, RunEvent};

const API_TOKEN_HEADER: &str = "X-CafePOS-Token";
const HEALTH_TIMEOUT: Duration = Duration::from_secs(25);
const SHUTDOWN_GRACE: Duration = Duration::from_secs(5);

struct Backend {
    child: Child,
    port: u16,
    token: String,
    data_dir: PathBuf,
}

#[derive(Default)]
struct BackendState {
    backend: Mutex<Option<Backend>>,
    /// Set when `start_backend` fails so the webview can show the reason and
    /// the sidecar log path instead of the app closing without explanation.
    startup_error: Mutex<Option<String>>,
}

#[derive(Serialize)]
struct BackendInfo {
    port: u16,
    token: String,
    data_dir: String,
}

#[tauri::command]
fn backend_info(state: tauri::State<'_, BackendState>) -> Result<BackendInfo, String> {
    // The webview can finish loading before `setup` returns; wait for the
    // handshake instead of failing the very first API call.
    let deadline = Instant::now() + Duration::from_secs(35);
    loop {
        // A fatal startup error is reported immediately, including when it is
        // set while this command is already waiting. The webview renders the
        // reason and sidecar.log path instead of the app closing silently.
        if let Some(message) = state
            .startup_error
            .lock()
            .ok()
            .and_then(|guard| guard.clone())
        {
            return Err(message);
        }
        {
            let guard = state
                .backend
                .lock()
                .map_err(|_| "Состояние бэкенда повреждено")?;
            if let Some(backend) = guard.as_ref() {
                return Ok(BackendInfo {
                    port: backend.port,
                    token: backend.token.clone(),
                    data_dir: backend.data_dir.to_string_lossy().to_string(),
                });
            }
        }
        if Instant::now() >= deadline {
            return Err("Бэкенд CafePOS не запустился".to_string());
        }
        thread::sleep(Duration::from_millis(200));
    }
}

fn app_data_dir() -> Result<PathBuf, String> {
    // Test/dev override; normal installs always use the platform location.
    if let Some(dir) = std::env::var_os("CAFEPOS_APP_DATA_DIR") {
        return Ok(PathBuf::from(dir));
    }
    #[cfg(target_os = "windows")]
    {
        // Mandatory: never write inside Program Files or the app bundle.
        let base = std::env::var_os("APPDATA")
            .map(PathBuf::from)
            .ok_or_else(|| "Не найдена папка %APPDATA%".to_string())?;
        return Ok(base.join("CafePOS"));
    }
    #[cfg(target_os = "macos")]
    {
        let home = std::env::var_os("HOME")
            .map(PathBuf::from)
            .ok_or_else(|| "Не найдена домашняя папка".to_string())?;
        return Ok(home
            .join("Library")
            .join("Application Support")
            .join("CafePOS"));
    }
    #[cfg(all(not(target_os = "windows"), not(target_os = "macos")))]
    {
        if let Some(base) = std::env::var_os("XDG_DATA_HOME") {
            return Ok(PathBuf::from(base).join("CafePOS"));
        }
        let home = std::env::var_os("HOME")
            .map(PathBuf::from)
            .ok_or_else(|| "Не найдена домашняя папка".to_string())?;
        Ok(home.join(".local").join("share").join("CafePOS"))
    }
}

fn random_token() -> String {
    let mut bytes = [0u8; 32];
    OsRng.fill_bytes(&mut bytes);
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

fn backend_command(app: &tauri::AppHandle) -> Result<Command, String> {
    if cfg!(debug_assertions) {
        // Development: run the real source tree so logs/edits are live.
        let backend_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../backend");
        let venv_python = if cfg!(windows) {
            backend_dir.join(".venv").join("Scripts").join("python.exe")
        } else {
            backend_dir.join(".venv").join("bin").join("python")
        };
        let python = if venv_python.is_file() {
            venv_python
        } else if cfg!(windows) {
            PathBuf::from("python")
        } else {
            PathBuf::from("python3")
        };
        let mut command = Command::new(python);
        command
            .arg("-m")
            .arg("app.main")
            .current_dir(&backend_dir)
            .env("PYTHONPATH", ".");
        return Ok(command);
    }

    // Production: the onedir PyInstaller sidecar is bundled as a resource.
    // Tauri exposes resources under `resource_dir()`; on some platforms the
    // resource directory is the executable directory itself, so both layouts
    // are accepted.
    let name = if cfg!(windows) {
        "cafepos-backend.exe"
    } else {
        "cafepos-backend"
    };
    let exe_dir = std::env::current_exe()
        .map_err(|err| format!("Не удалось определить папку приложения: {err}"))?
        .parent()
        .ok_or_else(|| "Не найдена папка приложения".to_string())?
        .to_path_buf();
    let resource_dir = app
        .path()
        .resource_dir()
        .map_err(|err| format!("Не найдена папка ресурсов: {err}"))?;
    let candidates = [
        resource_dir.join("cafepos-backend").join(name),
        resource_dir.join(name),
        exe_dir.join("cafepos-backend").join(name),
        exe_dir.join(name),
    ];
    let sidecar = candidates
        .iter()
        .find(|path| path.is_file())
        .ok_or_else(|| {
            format!(
                "Не найден бэкенд CafePOS. Проверены: {}",
                candidates
                    .iter()
                    .map(|path| path.to_string_lossy().to_string())
                    .collect::<Vec<_>>()
                    .join(", ")
            )
        })?;
    Ok(Command::new(sidecar))
}

fn spawn_stderr_logger(child: &mut Child, log_path: PathBuf) {
    let Some(stderr) = child.stderr.take() else {
        return;
    };
    thread::spawn(move || {
        let mut file = OpenOptions::new()
            .create(true)
            .append(true)
            .open(log_path)
            .ok();
        let reader = BufReader::new(stderr);
        for line in reader.lines().map_while(Result::ok) {
            if let Some(handle) = file.as_mut() {
                let _ = writeln!(handle, "{line}");
            }
        }
    });
}

fn wait_for_health(port: u16, token: &str) -> Result<(), String> {
    let url = format!("http://127.0.0.1:{port}/api/v1/health");
    let deadline = Instant::now() + HEALTH_TIMEOUT;
    let mut last_error = String::from("сервер не ответил");
    while Instant::now() < deadline {
        match ureq::get(&url)
            .set(API_TOKEN_HEADER, token)
            .timeout(Duration::from_millis(800))
            .call()
        {
            Ok(response) if response.status() == 200 => return Ok(()),
            Ok(response) => last_error = format!("HTTP {}", response.status()),
            Err(err) => last_error = err.to_string(),
        }
        thread::sleep(Duration::from_millis(250));
    }
    Err(format!(
        "Бэкенд CafePOS не запустился за {} с ({last_error})",
        HEALTH_TIMEOUT.as_secs()
    ))
}

fn start_backend(app: &tauri::AppHandle, state: &BackendState) -> Result<(), String> {
    let data_dir = app_data_dir()?;
    let log_dir = data_dir.join("logs");
    fs::create_dir_all(&data_dir)
        .map_err(|err| format!("Не удалось создать {}: {err}", data_dir.display()))?;
    fs::create_dir_all(&log_dir)
        .map_err(|err| format!("Не удалось создать {}: {err}", log_dir.display()))?;

    let token = random_token();
    let mut command = backend_command(app)?;
    command
        .env("CAFEPOS_DATA_DIR", &data_dir)
        .env("CAFEPOS_LOG_DIR", &log_dir)
        .env("CAFEPOS_API_TOKEN", &token)
        .env("CAFEPOS_PORT", "0")
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());

    #[cfg(target_os = "windows")]
    {
        use std::os::windows::process::CommandExt;
        // Do not flash a console window for the sidecar.
        command.creation_flags(0x0800_0000);
    }

    let mut child = command
        .spawn()
        .map_err(|err| format!("Не удалось запустить бэкенд CafePOS: {err}"))?;
    spawn_stderr_logger(&mut child, log_dir.join("sidecar.log"));

    // Any failure after spawn must reap the child; otherwise an app that stays
    // open to show the error would leave a stray sidecar running.
    let startup = (|| -> Result<u16, String> {
        let stdout = child
            .stdout
            .take()
            .ok_or_else(|| "Не удалось читать handshake бэкенда".to_string())?;
        let (sender, receiver) = mpsc::channel::<String>();
        thread::spawn(move || {
            for line in BufReader::new(stdout).lines().map_while(Result::ok) {
                if sender.send(line).is_err() {
                    break;
                }
            }
        });

        let first_line = receiver
            .recv_timeout(Duration::from_secs(30))
            .map_err(|_| "Бэкенд CafePOS не прислал handshake".to_string())?;
        let handshake: Value = serde_json::from_str(&first_line)
            .map_err(|err| format!("Некорректный handshake бэкенда: {err}"))?;
        if handshake.get("event").and_then(Value::as_str) != Some("ready") {
            return Err(format!("Бэкенд не готов: {first_line}"));
        }
        let port = handshake
            .get("port")
            .and_then(Value::as_u64)
            .ok_or_else(|| "В handshake нет порта".to_string())? as u16;

        wait_for_health(port, &token)?;
        Ok(port)
    })();
    let port = match startup {
        Ok(port) => port,
        Err(err) => {
            let _ = child.kill();
            let _ = child.wait();
            return Err(err);
        }
    };

    let mut guard = state
        .backend
        .lock()
        .map_err(|_| "Состояние бэкенда повреждено".to_string())?;
    *guard = Some(Backend {
        child,
        port,
        token,
        data_dir,
    });
    let _ = app.emit("backend-ready", port);
    Ok(())
}

fn record_startup_error(err: String) -> String {
    match app_data_dir() {
        Ok(dir) => {
            let log_path = dir.join("logs").join("sidecar.log");
            if let Some(parent) = log_path.parent() {
                let _ = fs::create_dir_all(parent);
            }
            if let Ok(mut file) = OpenOptions::new()
                .create(true)
                .append(true)
                .open(&log_path)
            {
                let _ = writeln!(file, "CafePOS shell: backend startup failed: {err}");
            }
            format!(
                "{err}\n\nПодробности записаны в:\n{}",
                log_path.display()
            )
        }
        Err(_) => err,
    }
}

fn stop_backend(state: &BackendState) {
    let backend = state
        .backend
        .lock()
        .ok()
        .and_then(|mut guard| guard.take());
    let Some(mut backend) = backend else {
        return;
    };

    let url = format!("http://127.0.0.1:{}/api/v1/shutdown", backend.port);
    let _ = ureq::post(&url)
        .set(API_TOKEN_HEADER, &backend.token)
        .timeout(Duration::from_secs(2))
        .call();

    let deadline = Instant::now() + SHUTDOWN_GRACE;
    loop {
        match backend.child.try_wait() {
            Ok(Some(_)) => return,
            Ok(None) if Instant::now() < deadline => thread::sleep(Duration::from_millis(150)),
            _ => break,
        }
    }
    let _ = backend.child.kill();
    let _ = backend.child.wait();
}

pub fn run() {
    let builder = tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.show();
                let _ = window.set_focus();
            }
        }))
        .manage(BackendState::default())
        .invoke_handler(tauri::generate_handler![backend_info])
        .setup(|app| {
            let state = app.state::<BackendState>();
            if let Err(err) = start_backend(&app.handle().clone(), state.inner()) {
                let message = record_startup_error(err);
                eprintln!("{message}");
                if let Ok(mut slot) = state.startup_error.lock() {
                    *slot = Some(message);
                }
            }
            // Keep the window alive even when the sidecar failed: the frontend
            // shows a Russian error screen with the log path instead of Tauri
            // aborting startup and closing immediately.
            Ok(())
        });

    let app = builder
        .build(tauri::generate_context!())
        .expect("failed to build CafePOS shell");

    app.run(|app_handle, event| {
        if let RunEvent::ExitRequested { .. } = event {
            if let Some(state) = app_handle.try_state::<BackendState>() {
                stop_backend(state.inner());
            }
        }
    });
}
