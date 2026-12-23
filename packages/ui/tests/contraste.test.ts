import { describe, expect, it } from "vitest";

import css from "../src/estilos.css?raw";
import { OVERLAY } from "../src/overlay";

/** Lê as variáveis de cor de um bloco (`:root` ou `.dark`) do CSS. */
function cores(seletor: string): Record<string, string> {
  const inicio = css.indexOf(`${seletor} {`);
  const bloco = css.slice(inicio, css.indexOf("}", inicio));
  const saida: Record<string, string> = {};
  for (const [, nome, valor] of bloco.matchAll(/--([a-z-]+):\s*(#[0-9a-f]{6});/g)) {
    saida[nome] = valor;
  }
  return saida;
}

function luminancia(hex: string): number {
  const canais = [1, 3, 5].map((i) => Number.parseInt(hex.slice(i, i + 2), 16) / 255);
  const [r, g, b] = canais.map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)) as [
    number,
    number,
    number,
  ];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** Razão de contraste do WCAG 2.x. */
function contraste(a: string, b: string): number {
  const [claro, escuro] = [luminancia(a), luminancia(b)].sort((x, y) => y - x) as [number, number];
  return (claro + 0.05) / (escuro + 0.05);
}

const FUNDOS = ["fundo", "superficie", "elevada"] as const;

/** Cores usadas como texto sobre qualquer fundo: o texto, os links (secundaria) e os estados (ADR 0015). */
const TEXTOS = [
  "texto",
  "texto-suave",
  "secundaria",
  "erro",
  "sucesso",
  "atencao",
  "info",
  "processamento",
  "neutro",
] as const;

const PARES = [
  ...TEXTOS.flatMap((frente) => FUNDOS.map((fundo) => [frente, fundo] as const)),
  ["primaria-texto", "primaria"],
  ["secundaria-texto", "secundaria"],
  ["aka-texto", "aka"],
] as const;

describe.each([":root", ".dark"])("contraste AA em %s", (seletor) => {
  const paleta = cores(seletor);

  it("tem todas as cores", () => {
    for (const [frente, fundo] of PARES) {
      expect(paleta[frente], frente).toMatch(/^#/);
      expect(paleta[fundo], fundo).toMatch(/^#/);
    }
  });

  it.each(PARES)("%s sobre %s ≥ 4,5:1", (frente, fundo) => {
    expect(contraste(paleta[frente] ?? "", paleta[fundo] ?? "")).toBeGreaterThanOrEqual(4.5);
  });
});

describe.each([":root", ".dark"])("símbolo da marca em %s", (seletor) => {
  it("o círculo passa de 3:1 (gráfico) sobre o fundo e a superfície", () => {
    const paleta = cores(seletor);
    expect(paleta.marca).toMatch(/^#/);
    for (const fundo of ["fundo", "superficie"]) {
      expect(contraste(paleta.marca, paleta[fundo] ?? ""), fundo).toBeGreaterThanOrEqual(3);
    }
  });
});

describe("overlay de pose (ADR 0015, decisão 7)", () => {
  it("a linha passa de 3:1 (gráfico) sobre o fundo do vídeo", () => {
    expect(contraste(OVERLAY.linha, cores(":root").video)).toBeGreaterThanOrEqual(3);
  });

  it("a linha tem ao menos 2 px na tela, e o contorno é mais largo", () => {
    expect(OVERLAY.espessuraLinha).toBeGreaterThanOrEqual(2);
    expect(OVERLAY.espessuraContorno).toBeGreaterThan(OVERLAY.espessuraLinha);
  });
});

describe("contraste", () => {
  it("preto sobre branco é 21:1", () => {
    expect(contraste("#000000", "#ffffff")).toBeCloseTo(21, 5);
  });
});
