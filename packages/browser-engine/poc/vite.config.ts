import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";

const here = fileURLToPath(new URL(".", import.meta.url));
const pkg = fileURLToPath(new URL("..", import.meta.url));
// Só o manifesto é servido de fora do pacote; o .onnx entra pelo seletor de arquivo e nunca é servido.
const manifest = fileURLToPath(new URL("../../../models/pose/yolo26/manifest.json", import.meta.url));

const ortVersion = (
  JSON.parse(readFileSync(new URL("../node_modules/onnxruntime-web/package.json", import.meta.url), "utf-8")) as {
    version: string;
  }
).version;

// Isolamento entre origens: permite SharedArrayBuffer e, com ele, várias threads no WebAssembly.
const isolation = {
  "Cross-Origin-Opener-Policy": "same-origin",
  "Cross-Origin-Embedder-Policy": "require-corp",
};

/** Páginas da POC (F04-04) e do benchmark (F04-05): só desenvolvimento, só na máquina local (decisão D3). */
export default defineConfig({
  root: here,
  define: { __ORT_VERSION__: JSON.stringify(ortVersion) },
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
  build: {
    outDir: fileURLToPath(new URL("../dist/poc", import.meta.url)),
    emptyOutDir: true,
    rolldownOptions: {
      input: {
        poc: fileURLToPath(new URL("index.html", import.meta.url)),
        bench: fileURLToPath(new URL("bench.html", import.meta.url)),
      },
    },
  },
});
