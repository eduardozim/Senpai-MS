import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";

const here = fileURLToPath(new URL(".", import.meta.url));
const pkg = fileURLToPath(new URL("..", import.meta.url));
// Só o manifesto é servido de fora do pacote; o .onnx entra pelo seletor de arquivo e nunca é servido.
const manifest = fileURLToPath(new URL("../../../models/pose/yolo26/manifest.json", import.meta.url));

// Isolamento entre origens: permite SharedArrayBuffer e, com ele, várias threads no WebAssembly.
const isolation = {
  "Cross-Origin-Opener-Policy": "same-origin",
  "Cross-Origin-Embedder-Policy": "require-corp",
};

/** Página da POC (F04-04): só desenvolvimento, só na máquina local (decisão D3). */
export default defineConfig({
  root: here,
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    headers: isolation,
    fs: { strict: true, allow: [pkg, manifest] },
  },
  preview: { host: "127.0.0.1", port: 4173, strictPort: true, headers: isolation },
  optimizeDeps: { exclude: ["onnxruntime-web"] },
  worker: { format: "es" },
  build: { outDir: fileURLToPath(new URL("../dist/poc", import.meta.url)), emptyOutDir: true },
});
