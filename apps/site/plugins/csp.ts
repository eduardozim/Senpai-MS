/**
 * Content-Security-Policy do site (F07-02, #136; decisão Z4).
 *
 * Entra só no build, como <meta>: o servidor de desenvolvimento do Vite injeta scripts inline e seria bloqueado.
 * O site não chama a API nem terceiros: só busca config.json e ambientes.json na própria origem.
 */
import type { Plugin } from "vite";

export const POLITICA_CSP = [
  "default-src 'self'",
  "script-src 'self'",
  "style-src 'self'",
  "img-src 'self' data:",
  "font-src 'self' data:",
  "connect-src 'self'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'none'",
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
