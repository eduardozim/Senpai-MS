import { describe, expect, it } from "vitest";

import {
  arredondarDeslocamento,
  DERIVA_MAXIMA_MS,
  DESLOCAMENTO_MAXIMO_MS,
  deslocamentoValido,
  duracaoDoQuadro,
  linhaDoTempo,
  posicaoNoVideo,
  precisaReposicionar,
} from "../src/analise/sincronia";

describe("linha do tempo (F08-04a)", () => {
  it("vazia, de 1 a 4 vídeos, com deslocamentos negativos e positivos", () => {
    expect(linhaDoTempo([])).toEqual({ inicioMs: 0, fimMs: 0 });
    expect(linhaDoTempo([{ deslocamentoMs: 0, duracaoMs: 2000 }])).toEqual({ inicioMs: 0, fimMs: 2000 });
    expect(
      linhaDoTempo([
        { deslocamentoMs: 0, duracaoMs: 2000 },
        { deslocamentoMs: -500, duracaoMs: 1000 },
        { deslocamentoMs: 1500, duracaoMs: 3000 },
        { deslocamentoMs: 200, duracaoMs: 100 },
      ]),
    ).toEqual({ inicioMs: -500, fimMs: 4500 });
  });

  it("vídeos sem duração conhecida marcam só o começo", () => {
    expect(linhaDoTempo([{ deslocamentoMs: 300, duracaoMs: null }])).toEqual({ inicioMs: 300, fimMs: 300 });
    expect(
      linhaDoTempo([
        { deslocamentoMs: 0, duracaoMs: 1000 },
        { deslocamentoMs: 2500, duracaoMs: null },
      ]),
    ).toEqual({ inicioMs: 0, fimMs: 2500 });
  });
});

describe("posição no vídeo", () => {
  const faixa = { deslocamentoMs: 500, duracaoMs: 2000 };

  it("dentro do trecho, nos limites e fora dele", () => {
    expect(posicaoNoVideo(1500, faixa)).toBe(1000);
    expect(posicaoNoVideo(500, faixa)).toBe(0);
    expect(posicaoNoVideo(2500, faixa)).toBe(2000);
    expect(posicaoNoVideo(499.9, faixa)).toBeNull();
    expect(posicaoNoVideo(2500.1, faixa)).toBeNull();
  });

  it("deslocamento negativo e duração desconhecida", () => {
    expect(posicaoNoVideo(0, { deslocamentoMs: -300, duracaoMs: 1000 })).toBe(300);
    expect(posicaoNoVideo(99_000, { deslocamentoMs: 0, duracaoMs: null })).toBe(99_000);
    expect(posicaoNoVideo(-1, { deslocamentoMs: 0, duracaoMs: null })).toBeNull();
  });
});

describe("deriva (S2)", () => {
  it("até 100 ms não reposiciona; acima, reposiciona, para os dois lados", () => {
    expect(DERIVA_MAXIMA_MS).toBe(100);
    expect(precisaReposicionar(1100, 1000)).toBe(false);
    expect(precisaReposicionar(900, 1000)).toBe(false);
    expect(precisaReposicionar(1100.001, 1000)).toBe(true);
    expect(precisaReposicionar(899.999, 1000)).toBe(true);
    expect(precisaReposicionar(1050, 1000, 40)).toBe(true);
  });
});

describe("quadro e deslocamento", () => {
  it("duração do quadro a 25, 30 e 60 fps", () => {
    expect(duracaoDoQuadro(25)).toBe(40);
    expect(duracaoDoQuadro(30)).toBeCloseTo(33.333, 3);
    expect(duracaoDoQuadro(60)).toBeCloseTo(16.667, 3);
  });

  it("arredonda para 3 casas e confere o limite de 10 minutos", () => {
    expect(arredondarDeslocamento(566.66666)).toBe(566.667);
    expect(arredondarDeslocamento(-33.3334)).toBe(-33.333);
    expect(DESLOCAMENTO_MAXIMO_MS).toBe(600_000);
    expect(deslocamentoValido(600_000)).toBe(true);
    expect(deslocamentoValido(-600_000)).toBe(true);
    expect(deslocamentoValido(600_000.001)).toBe(false);
    expect(deslocamentoValido(Number.NaN)).toBe(false);
    expect(deslocamentoValido(Number.POSITIVE_INFINITY)).toBe(false);
  });
});
