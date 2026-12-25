import { describe, expect, it } from "vitest";

import paginaAmbientes from "../ambientes/index.html?raw";
import paginaDojo from "../dojo/index.html?raw";
import paginaInicio from "../index.html?raw";
import paginaMetodologia from "../metodologia/index.html?raw";
import paginaPerguntas from "../perguntas/index.html?raw";
import paginaRecursos from "../recursos/index.html?raw";
import paginaTecnologia from "../tecnologia/index.html?raw";
import faviconSistema from "../../frontend/public/favicon.svg?raw";
import favicon from "../public/favicon.svg?raw";
import robots from "../public/robots.txt?raw";

const fontes = import.meta.glob<string>(["../src/**/*.{ts,tsx}", "!../src/paginas/ambientes.tsx"], {
  query: "?raw",
  import: "default",
  eager: true,
});
const publicos = import.meta.glob("../public/*", { query: "?url", import: "default", eager: true });

describe("favicon (identidade visual v2.0, #175)", () => {
  it("é a versão micro da marca, sem hanko, sem script e sem referência externa", () => {
    expect(favicon).toMatch(/^<svg xmlns="http:\/\/www\.w3\.org\/2000\/svg" viewBox="0 0 512 512">/);
    expect(favicon).toMatch(/prefers-color-scheme: dark/);
    // Sem script, link, imagem embutida nem texto (o selo hanko tem kanji, que ainda espera validação).
    expect(favicon).not.toMatch(/<script|href|url\(|<image|<text/i);
  });

  it("o site e o sistema usam o mesmo arquivo", () => {
    expect(faviconSistema).toBe(favicon);
  });
});

/** As páginas públicas do site (handoff v2.1 + páginas explicativas comerciais). */
const PUBLICAS = [paginaRecursos, paginaTecnologia, paginaMetodologia, paginaDojo, paginaPerguntas];

describe("páginas", () => {
  it("só a subpágina de ambientes pede para não ser indexada", () => {
    expect(paginaAmbientes).toMatch(/<meta name="robots" content="noindex, nofollow" \/>/);
    for (const pagina of [paginaInicio, ...PUBLICAS]) {
      expect(pagina).not.toMatch(/noindex/);
    }
  });

  it("todas as páginas começam em PT-BR, têm o favicon e montam #raiz", () => {
    for (const pagina of [paginaInicio, ...PUBLICAS, paginaAmbientes]) {
      expect(pagina).toMatch(/<link rel="icon" href="\/favicon.svg"/);
      expect(pagina).toMatch(/<html lang="pt-BR">/);
      expect(pagina).toMatch(/<div id="raiz"><\/div>/);
    }
  });

  it("nada fora da subpágina e do carregador aponta para ambientes", () => {
    for (const pagina of [paginaInicio, ...PUBLICAS]) {
      expect(pagina).not.toMatch(/ambientes/);
    }
    expect(robots).not.toMatch(/ambientes/i);
    for (const [arquivo, codigo] of Object.entries(fontes)) {
      if (arquivo.endsWith("/config.ts") || arquivo.endsWith("/ambientes-main.tsx") || arquivo.includes("/locales/")) {
        continue;
      }
      expect(codigo, arquivo).not.toMatch(/\/ambientes/);
    }
  });

  it("não há sitemap", () => {
    expect(Object.keys(publicos).some((arquivo) => arquivo.includes("sitemap"))).toBe(false);
    expect(robots).not.toMatch(/sitemap/i);
  });
});
