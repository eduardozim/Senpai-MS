import type { HtmlTagDescriptor, IndexHtmlTransformHook } from "vite";
import { describe, expect, it } from "vitest";

import { pluginCsp, POLITICA_CSP } from "../plugins/csp";

describe("pluginCsp", () => {
  it("só age no build", () => {
    expect(pluginCsp().apply).toBe("build");
  });

  it("injeta a política como <meta> no começo do <head>", () => {
    const transformar = pluginCsp().transformIndexHtml as { order: string; handler: IndexHtmlTransformHook };
    expect(transformar.order).toBe("pre");
    const tags = transformar.handler.call({} as never, "", {} as never) as HtmlTagDescriptor[];
    expect(tags).toEqual([
      {
        tag: "meta",
        attrs: { "http-equiv": "Content-Security-Policy", content: POLITICA_CSP },
        injectTo: "head-prepend",
      },
    ]);
  });

  it("a política não libera script inline, eval nem outras origens", () => {
    expect(POLITICA_CSP).toContain("script-src 'self'");
    expect(POLITICA_CSP).toContain("object-src 'none'");
    expect(POLITICA_CSP).toContain("connect-src 'self'");
    expect(POLITICA_CSP).not.toMatch(/unsafe-inline|unsafe-eval|\*|https?:/);
  });
});
