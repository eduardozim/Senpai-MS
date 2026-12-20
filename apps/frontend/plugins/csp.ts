/**
 * Content-Security-Policy do sistema (F07-03, #138), como <meta> e só no build: o servidor de desenvolvimento do
 * Vite injeta scripts inline. A API e o WebSocket ficam na mesma origem ("connect-src 'self'"). O QR code do MFA é
 * uma imagem data:. O vídeo do resultado aceita blob: (o arquivo local reaberto no player). A análise com pose
 * (F07-05) vai precisar de 'wasm-unsafe-eval', com proposta própria.
 */
import type { Plugin } from "vite";

export const POLITICA_CSP = [
  "default-src 'self'",
  "script-src 'self'",
  "style-src 'self'",
  "img-src 'self' data:",
  "font-src 'self' data:",
  "connect-src 'self'",
  // O player do resultado reabre o vídeo local por um endereço blob: (F07-06b; decisão do responsável em 2026-12-19).
  "media-src 'self' blob:",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
].join("; ");

export function pluginCsp(politica: string = POLITICA_CSP): Plugin {
  return {
    name: "senpai-csp",
    apply: "build",
    transformIndexHtml: {
      order: "pre",
      handler: () => [
        {
          tag: "meta",
          attrs: { "http-equiv": "Content-Security-Policy", content: politica },
          injectTo: "head-prepend",
        },
      ],
    },
  };
}
