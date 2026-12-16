import { describe, expect, it } from "vitest";

import en from "../src/locales/en/comum.json";
import ja from "../src/locales/ja/comum.json";
import pt from "../src/locales/pt-BR/comum.json";
import { chavesPlanas, conferirDicionarios, textosLiterais } from "../src/qualidade";

const fontes = import.meta.glob<string>("../src/**/*.tsx", { query: "?raw", import: "default", eager: true });

describe("dicionários do design system", () => {
  it("EN e JA têm as mesmas chaves do PT-BR, e o PT-BR não tem texto em branco", () => {
    expect(conferirDicionarios({ "pt-BR": pt, en, ja })).toEqual([]);
  });

  it("os componentes não têm texto literal", () => {
    expect(Object.keys(fontes).length).toBeGreaterThan(0);
    for (const [arquivo, codigo] of Object.entries(fontes)) {
      expect(textosLiterais(arquivo, codigo), arquivo).toEqual([]);
    }
  });
});

describe("conferirDicionarios", () => {
  it("acha chave faltando, chave a mais, valor que não é texto e PT-BR em branco", () => {
    const problemas = conferirDicionarios({
      "pt-BR": { a: { b: "x", c: " " }, d: 1 },
      en: { a: { b: "" }, d: "", e: "y" },
      ja: { a: { b: 2, c: "" }, d: "" },
    });
    expect(problemas).toEqual([
      "pt-BR: a.c está em branco",
      "pt-BR: d não é texto",
      "en: falta a.c",
      "en: e não existe em pt-BR",
      "ja: a.b não é texto",
    ]);
  });

  it("achata listas como folhas", () => {
    expect([...chavesPlanas({ a: [1, 2], b: { c: null } })]).toEqual([
      ["a", [1, 2]],
      ["b.c", null],
    ]);
  });
});

describe("textosLiterais", () => {
  it("acha texto entre tags e atributos traduzíveis literais", () => {
    const codigo = [
      "export const A = () => (",
      '  <div title="Dica" data-x="ok" aria-label={"Rótulo"}>',
      "    Olá",
      "    <img alt={`foto`} />",
      '    <input placeholder={t("x")} />',
      "    {MARCA}",
      "  </div>",
      ");",
    ].join("\n");
    expect(textosLiterais("a.tsx", codigo)).toEqual([
      '2: title="Dica"',
      '2: aria-label={"Rótulo"}',
      "3: Olá",
      "4: alt={`foto`}",
    ]);
  });
});
