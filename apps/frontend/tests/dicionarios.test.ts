import { chavesPlanas, conferirDicionarios, textosLiterais } from "@senpai/ui/qualidade";
import { describe, expect, it } from "vitest";

import openapiBruto from "../../backend/openapi.json?raw";
import en from "../src/locales/en/sistema.json";
import ja from "../src/locales/ja/sistema.json";
import pt from "../src/locales/pt-BR/sistema.json";

const fontes = import.meta.glob<string>("../src/**/*.tsx", { query: "?raw", import: "default", eager: true });

/** Códigos citados nas respostas de erro do contrato, como "Sessão expirada (`sessao-expirada`)". */
function codigosDoContrato(): Set<string> {
  const contrato = JSON.parse(openapiBruto) as {
    info: { description: string };
    paths: Record<string, Record<string, { responses?: Record<string, { description?: string }> }>>;
  };
  const textos = [contrato.info.description];
  for (const operacoes of Object.values(contrato.paths)) {
    for (const operacao of Object.values(operacoes)) {
      for (const [status, resposta] of Object.entries(operacao.responses ?? {})) {
        if (Number(status) >= 400 && resposta.description !== undefined) {
          textos.push(resposta.description);
        }
      }
    }
  }
  const codigos = new Set<string>();
  for (const texto of textos) {
    for (const [, codigo] of texto.matchAll(/`([a-z]+(?:-[a-z]+)+)`/g)) {
      codigos.add(codigo);
    }
  }
  return codigos;
}

describe("dicionários do sistema", () => {
  it("EN e JA têm as mesmas chaves do PT-BR, e o PT-BR não tem texto em branco", () => {
    expect(conferirDicionarios({ "pt-BR": pt, en, ja })).toEqual([]);
  });

  it("todo código de erro do contrato tem texto em PT-BR (decisão AA8)", () => {
    const codigos = codigosDoContrato();
    expect(codigos.size).toBeGreaterThan(50);
    expect(codigos).toContain("servidor-ocupado");
    const chaves = chavesPlanas(pt);
    const faltando = [...codigos].filter((codigo) => !chaves.has(`erros.${codigo}`));
    expect(faltando).toEqual([]);
  });

  it("as telas e componentes não têm texto literal", () => {
    expect(Object.keys(fontes).length).toBeGreaterThan(5);
    for (const [arquivo, codigo] of Object.entries(fontes)) {
      expect(textosLiterais(arquivo, codigo), arquivo).toEqual([]);
    }
  });
});
