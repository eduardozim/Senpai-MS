import { conferirDicionarios, textosLiterais } from "@senpai/ui/qualidade";
import { describe, expect, it } from "vitest";

import { IDS_AMBIENTES } from "../src/config";
import en from "../src/locales/en/site.json";
import ja from "../src/locales/ja/site.json";
import pt from "../src/locales/pt-BR/site.json";

const fontes = import.meta.glob<string>("../src/**/*.tsx", { query: "?raw", import: "default", eager: true });

describe("dicionários do site", () => {
  it("EN e JA têm as mesmas chaves do PT-BR, e o PT-BR não tem texto em branco", () => {
    expect(conferirDicionarios({ "pt-BR": pt, en, ja })).toEqual([]);
  });

  it("todo ambiente conhecido tem nome no dicionário", () => {
    expect(Object.keys(pt.ambientes.nomes).sort()).toEqual([...IDS_AMBIENTES].sort());
  });

  it("as páginas e componentes não têm texto literal", () => {
    expect(Object.keys(fontes).length).toBeGreaterThan(0);
    for (const [arquivo, codigo] of Object.entries(fontes)) {
      expect(textosLiterais(arquivo, codigo), arquivo).toEqual([]);
    }
  });
});
