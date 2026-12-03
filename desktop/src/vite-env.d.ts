/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Base URL of the API. Defaults to "/api/v1" (proxied to the sidecar in dev). */
  readonly VITE_API_BASE?: string;
  /** Launch token injected by the Tauri shell. Defaults to the dev token. */
  readonly VITE_API_TOKEN?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
