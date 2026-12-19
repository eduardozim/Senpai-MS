import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

import { pluginCsp } from "./plugins/csp.ts";
import { pluginModeloLocal } from "./plugins/modelo-local.ts";

/** A API local (Compose) na porta 8080; o Vite a serve na mesma origem do sistema, WebSocket incluído (/api/v1/ws). */
const API = "http://localhost:8080";

/**
 * Isolamento entre origens (F07-05a, #147; decisão DD4): libera o SharedArrayBuffer e, com ele, várias threads no
 * WebAssembly quando o motor cai para a CPU. O sistema não carrega nada de outra origem. Os cabeçalhos de produção
 * ficam para a F12.
 */
const ISOLAMENTO = {
  "Cross-Origin-Opener-Policy": "same-origin",
  "Cross-Origin-Embedder-Policy": "require-corp",
};

export default defineConfig({
  plugins: [react(), tailwindcss(), pluginCsp(), pluginModeloLocal()],
  server: {
    port: 5173,
    strictPort: true,
    headers: ISOLAMENTO,
    proxy: { "/api": { target: API, ws: true } },
  },
  preview: { port: 5173, strictPort: true },
  // O ONNX Runtime Web carrega os .wasm ao lado do próprio módulo: fica fora da otimização de dependências.
  optimizeDeps: { exclude: ["onnxruntime-web"] },
  worker: { format: "es" },
});
