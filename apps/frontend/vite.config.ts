import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

import { pluginCsp } from "./plugins/csp.ts";

/** A API local (Compose) na porta 8080; o Vite a serve na mesma origem do sistema, WebSocket incluído (/api/v1/ws). */
const API = "http://localhost:8080";

export default defineConfig({
  plugins: [react(), tailwindcss(), pluginCsp()],
  server: {
    port: 5173,
    strictPort: true,
    proxy: { "/api": { target: API, ws: true } },
  },
  preview: { port: 5173, strictPort: true },
});
