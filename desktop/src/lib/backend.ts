// Backend discovery.
//
// In the packaged desktop app the Rust shell spawns the Python sidecar on a
// random loopback port with a random launch token. `backend_info` returns both
// after the shell has read the handshake and verified /health. In a plain
// browser (Vite dev, Vitest, Playwright) the relative `/api/v1` proxy and the
// dev token are used, exactly as before.

import { invoke } from "@tauri-apps/api/core";

export interface BackendRuntime {
  base: string;
  token: string;
  dataDir?: string;
}

interface BackendInfo {
  port: number;
  token: string;
  data_dir: string;
}

let runtime: BackendRuntime | null = null;

export function isTauri(): boolean {
  return typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
}

export async function initBackend(): Promise<void> {
  if (!isTauri()) {
    runtime = null;
    return;
  }
  const info = await invoke<BackendInfo>("backend_info");
  runtime = {
    base: `http://127.0.0.1:${info.port}/api/v1`,
    token: info.token,
    dataDir: info.data_dir,
  };
}

export function backendBase(): string {
  const fallback = import.meta.env.VITE_API_BASE ?? "/api/v1";
  return (runtime?.base ?? fallback).replace(/\/$/, "");
}

export function backendToken(): string {
  return runtime?.token ?? import.meta.env.VITE_API_TOKEN ?? "dev-token";
}
