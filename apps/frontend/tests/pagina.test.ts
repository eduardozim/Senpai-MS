import type { HtmlTagDescriptor, IndexHtmlTransformHook } from "vite";
import { describe, expect, it } from "vitest";

import pagina from "../index.html?raw";
import { pluginCsp, POLITICA_CSP } from "../plugins/csp";
import config from "../public/config.json";
import robots from "../public/robots.txt?raw";

describe("index.html", () => {
  it("fica fora dos buscadores em todos os ambientes (decisão AA5)", () => {
    expect(pagina).toMatch(/<meta name="robots" content="noindex, nofollow" \/>/);
    expect(robots).toMatch(/Disallow: \//);
  });

  it("não manda o endereço para outros sites (decisão AA9)", () => {
    expect(pagina).toMatch(/<meta name="referrer" content="no-referrer" \/>/);
  });

  it("config.json de desenvolvimento aponta para o site local", () => {
    expect(config).toEqual({ ambiente: "dev", site: "http://localhost:5175" });
  });
});

describe("pluginCsp", () => {
  it("só age no build e injeta a política no começo do <head>", () => {
    const plugin = pluginCsp();
    expect(plugin.apply).toBe("build");
    const transformar = plugin.transformIndexHtml as { order: string; handler: IndexHtmlTransformHook };
    const tags = transformar.handler.call({} as never, "", {} as never) as HtmlTagDescriptor[];
    expect(tags[0]?.attrs).toEqual({ "http-equiv": "Content-Security-Policy", content: POLITICA_CSP });
  });

  it("a política não libera script inline, eval nem outras origens", () => {
    expect(POLITICA_CSP).toContain("connect-src 'self'");
    expect(POLITICA_CSP).not.toMatch(/unsafe-inline|unsafe-eval|\*|https?:/);
  });

  it("blob: só vale para o vídeo do player (F07-06b)", () => {
    const diretivas = POLITICA_CSP.split("; ");
    expect(diretivas).toContain("media-src 'self' blob:");
    expect(diretivas.filter((diretiva) => diretiva.includes("blob:"))).toEqual(["media-src 'self' blob:"]);
  });
});
