/** A cor da fita e onde ela contraria os nomes (LR3 a LR7, #320), com pixels e leituras de mentira. */
import { describe, expect, it } from "vitest";

import { corDaFita, type Cor } from "../src/fitas/cor";
import { acharTrocas, nota, type Leitura, type QuadroDoVideo } from "../src/fitas/trocas";
import type { Trecho } from "../src/laboratorio";

describe("cor da fita", () => {
  const pixels = (...cores: [number, number, number][]) =>
    new Uint8ClampedArray(cores.flatMap(([r, g, b]) => [r, g, b, 255]));

  it.each<[string, [number, number, number], Cor]>([
    ["vermelho vivo", [200, 20, 30], { vermelho: 1, branco: 0 }],
    ["vermelho puxando para o laranja", [200, 40, 20], { vermelho: 1, branco: 0 }],
    ["laranja do piso", [200, 130, 60], { vermelho: 0, branco: 0 }],
    ["rosa, de matiz longe do vermelho", [200, 20, 120], { vermelho: 0, branco: 0 }],
    ["vermelho no escuro", [70, 5, 5], { vermelho: 0, branco: 0 }],
    ["branco", [230, 230, 220], { vermelho: 0, branco: 1 }],
    ["cinza", [120, 120, 120], { vermelho: 0, branco: 0 }],
    ["azul do hakama", [20, 20, 90], { vermelho: 0, branco: 0 }],
    ["preto", [0, 0, 0], { vermelho: 0, branco: 0 }],
  ])("%s", (_nome, cor, esperado) => {
    expect(corDaFita(pixels(cor))).toEqual(esperado);
  });

  it("devolve a parte de cada cor no recorte", () => {
    expect(corDaFita(pixels([200, 20, 30], [230, 230, 230], [0, 0, 0], [0, 0, 0]))).toEqual({
      vermelho: 0.25,
      branco: 0.25,
    });
  });
});

const VERMELHA: Cor = { vermelho: 0.1, branco: 0 };
const BRANCA: Cor = { vermelho: 0, branco: 0.2 };
const NADA: Cor = { vermelho: 0, branco: 0 };

it("a nota vai de nomes trocados a nomes certos, e sem fita fica em zero", () => {
  expect(nota([VERMELHA, BRANCA])).toBe(2);
  expect(nota([BRANCA, VERMELHA])).toBe(-2);
  expect(nota([NADA, NADA])).toBe(0);
  expect(nota([NADA, { vermelho: 0.02, branco: 0 }])).toBe(-0.5);
});

describe("onde os lados podem estar trocados", () => {
  const FIM = 20_000;
  const trecho = (ms: number, ate_ms: number, extra: Partial<Trecho> = {}): Trecho => ({
    pedaco: 0,
    posicao: ms / 100,
    ms,
    ate_ms,
    lutadores: [0, 1],
    perdidos: [false, false],
    cobertos: [false, false],
    situacao: "concluido",
    lados: "fita",
    conferido: false,
    ...extra,
  });
  /** A 10 quadros por segundo; os dois se encostam de `junto[0]` a `junto[1]`. */
  const quadros = (junto: [number, number] = [-1, -1]): QuadroDoVideo[] =>
    Array.from({ length: FIM / 100 + 1 }, (_, i) => ({
      ms: i * 100,
      pedaco: 0,
      posicao: i,
      pessoas: [
        [0.1, 0.2, 0.2, 0.8],
        i * 100 >= junto[0] && i * 100 <= junto[1] ? [0.15, 0.2, 0.25, 0.8] : [0.5, 0.2, 0.6, 0.8],
      ],
      lutadores: [0, 1],
      duvida: [false, false],
      troncos: [null, null],
    }));
  /** Uma leitura a cada 200 ms; `quando` diz o que se vê nas costas de cada um. */
  const leituras = (quando: (ms: number) => readonly [Cor, Cor] | null): Leitura[] =>
    Array.from({ length: FIM / 200 + 1 }, (_, i) => i * 200).flatMap((ms) => {
      const cores = quando(ms);
      return cores === null ? [] : [{ ms, cores }];
    });
  const certo = [VERMELHA, BRANCA] as const;
  const trocado = [BRANCA, VERMELHA] as const;

  it("com os nomes certos ou sem fita à vista, não opina", () => {
    expect(
      acharTrocas(
        [trecho(0, FIM)],
        leituras(() => certo),
        quadros(),
      ),
    ).toEqual([]);
    expect(
      acharTrocas(
        [trecho(0, FIM)],
        leituras(() => [NADA, NADA]),
        quadros(),
      ),
    ).toEqual([]);
    expect(acharTrocas([trecho(0, FIM)], [], quadros())).toEqual([]);
  });

  it("a troca começa logo depois do cruzamento, no primeiro quadro com os dois separados", () => {
    const [troca, ...resto] = acharTrocas(
      [trecho(0, FIM)],
      leituras((ms) => (ms < 5000 ? certo : ms < 7000 ? [NADA, NADA] : trocado)),
      quadros([4800, 5500]),
    );
    expect(resto).toEqual([]);
    expect(troca.de).toBe(5600);
    expect(troca.quadro.posicao).toBe(56);
    expect(troca.ate).toBe(FIM);
  });

  it("uma leitura errada no meio não divide a troca; duas trocas separadas são dois avisos", () => {
    const uma = leituras((ms) => (ms < 5000 || ms === 9000 ? certo : trocado));
    expect(acharTrocas([trecho(0, FIM)], uma, quadros())).toHaveLength(1);
    const duas = leituras((ms) => ((ms >= 3000 && ms < 7000) || ms >= 14_000 ? trocado : certo));
    expect(acharTrocas([trecho(0, FIM)], duas, quadros()).map(({ de }) => de)).toEqual([2900, 13_900]);
  });

  it("uma troca de menos de um segundo não vira aviso", () => {
    const curta = leituras((ms) => (ms >= 5000 && ms < 5800 ? trocado : certo));
    expect(acharTrocas([trecho(0, FIM)], curta, quadros())).toEqual([]);
  });

  it("poucas leituras na janela não bastam", () => {
    const raras = leituras((ms) => (ms % 1000 === 0 ? trocado : null));
    expect(acharTrocas([trecho(0, FIM)], raras, quadros())).toEqual([]);
  });

  it("cada marca é conferida à parte, e sem lado conhecido não há aviso", () => {
    const l = leituras(() => trocado);
    expect(
      acharTrocas([trecho(0, 5000), trecho(5000, 6000), trecho(6000, FIM)], l, quadros()).map(({ de }) => de),
    ).toEqual([0, 6000]);
    expect(acharTrocas([trecho(0, FIM, { lados: "sem-fita" })], l, quadros())).toEqual([]);
    expect(acharTrocas([trecho(0, FIM, { lados: null })], l, quadros())).toEqual([]);
  });

  it("a marca que a pessoa conferiu não pergunta de novo, mas uma troca mais adiante sim", () => {
    expect(
      acharTrocas(
        [trecho(0, FIM, { conferido: true })],
        leituras(() => trocado),
        quadros(),
      ),
    ).toEqual([]);
    const depois = leituras((ms) => (ms < 9000 ? certo : trocado));
    expect(acharTrocas([trecho(0, FIM, { conferido: true })], depois, quadros())).toHaveLength(1);
  });
});
