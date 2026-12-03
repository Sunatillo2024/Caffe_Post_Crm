import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import { initBackend } from "./lib/backend";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/auth.css";
import "./components/keyboard/virtual-keyboard.css";

async function bootstrap() {
  const root = ReactDOM.createRoot(document.getElementById("root")!);
  try {
    // In the packaged app this waits only until the shell has read the sidecar
    // handshake and verified /health; in a browser it resolves immediately.
    await initBackend();
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    root.render(
      <div className="page">
        <div className="card">
          <div className="card__body" style={{ padding: 28 }}>
            <div style={{ fontSize: 20, fontWeight: 700, marginBottom: 10 }}>
              CafePOS не удалось запустить
            </div>
            <div className="muted" style={{ marginBottom: 8 }}>
              Локальный сервер приложения не запустился. Перезапустите CafePOS;
              если ошибка повторяется, передайте разработчику текст ниже и файл
              журнала.
            </div>
            <pre
              role="alert"
              style={{
                margin: 0,
                padding: 12,
                borderRadius: 8,
                background: "var(--surface-2, #f4f4f5)",
                color: "var(--text-2, #3f3f46)",
                fontSize: 13,
                lineHeight: 1.45,
                whiteSpace: "pre-wrap",
                wordBreak: "break-word",
                maxHeight: "55vh",
                overflow: "auto",
                userSelect: "text",
              }}
            >
              {message}
            </pre>
          </div>
        </div>
      </div>,
    );
    return;
  }

  root.render(
    <React.StrictMode>
      <App />
    </React.StrictMode>,
  );
}

void bootstrap();
