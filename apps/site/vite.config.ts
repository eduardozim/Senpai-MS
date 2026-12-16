import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

import { pluginCsp } from "./plugins/csp.ts";

// Duas páginas, sem roteador (decisão Z4): a homepage e a subpágina de ambientes, que só abre por link direto.
export default defineConfig({
  // Várias páginas: caminho desconhecido é 404, não a homepage (o padrão "spa" devolve o index.html).
  appType: "mpa",
  plugins: [react(), tailwindcss(), pluginCsp()],
  server: { port: 5175, strictPort: true },
  preview: { port: 5175, strictPort: true },
  build: {
    rolldownOptions: {
      input: { inicio: "index.html", ambientes: "ambientes/index.html" },
    },
  },
});
