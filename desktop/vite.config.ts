import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev: the FastAPI sidecar runs separately on its own port, so `/api` is proxied
// to it here. That keeps requests same-origin and avoids CORS in development.
const backendTarget = process.env.CAFEPOS_API_TARGET ?? "http://127.0.0.1:8010";

export default defineConfig({
  plugins: [react()],
  clearScreen: false,
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": { target: backendTarget, changeOrigin: true },
    },
  },
  build: { target: "chrome105" },
});
