import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

import { pluginCsp } from "./plugins/csp.ts";

// Várias páginas, sem roteador (decisão Z4): a homepage, as páginas do handoff v2.1 (#184) e a subpágina de ambientes,
// que só abre por link direto.
export default defineConfig({
  // Várias páginas: caminho desconhecido é 404, não a homepage (o padrão "spa" devolve o index.html).
  appType: "mpa",
  plugins: [react(), tailwindcss(), pluginCsp()],
  server: { port: 5175, strictPort: true },
  // O @senpai/ui vem do workspace como código-fonte. Reforço da #144: com esta lista, o Vite otimiza juntas, já na
  // partida, as dependências do site e do @senpai/ui. Quando o teste da homepage falhou, a página tinha um React
  // carregado fora do otimizador ("Invalid hook call"). Uma dependência nova do @senpai/ui precisa entrar aqui.
  optimizeDeps: {
    include: [
      "react",
      "react-dom/client",
      "react/jsx-dev-runtime",
      "react-i18next",
      "i18next",
      "i18next-browser-languagedetector",
      "radix-ui",
      "lucide-react",
      "class-variance-authority",
      "clsx",
      "tailwind-merge",
    ],
  },
  preview: { port: 5175, strictPort: true },
  build: {
    rolldownOptions: {
      input: {
        inicio: "index.html",
        recursos: "recursos/index.html",
        tecnologia: "tecnologia/index.html",
        metodologia: "metodologia/index.html",
        dojo: "dojo/index.html",
        perguntas: "perguntas/index.html",
        ambientes: "ambientes/index.html",
      },
    },
  },
});
