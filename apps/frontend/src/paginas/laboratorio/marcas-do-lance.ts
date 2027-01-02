import type { Lance } from "../../laboratorio";

/** O que a pessoa diz de uma marca em que não viu golpe: que não foi, ou que não sabe. */
export type SemGolpe = "nao-golpe" | "descartar";
type Sugestao = Lance["sugestoes"][number];
/** Uma marca do lance: as sugestões do mesmo instante, com um número só (LY1). */
export interface Numerada {
  ms: number;
  sugestoes: Sugestao[];
}

const MESMA_MARCA_MS = 500;
/** Até aqui, o quadro da tela ainda é o da marca; e o golpe já salvo é dela. */
export const PERTO_DA_MARCA_MS = 500;
/** O instante do golpe pode ter sido levado para mais longe da marca, que ficou sem outra resposta. */
const AJUSTADO_MS = 1000;
/** Uma marca "Não tem golpe" a até esta distância de um golpe do mesmo lutador não treina (LY7), como no servidor. */
const MESMO_GOLPE_MS = 1000;

export function numerar(sugestoes: readonly Sugestao[]): Numerada[] {
  const marcas: Numerada[] = [];
  for (const sugestao of sugestoes) {
    const ultima = marcas.at(-1);
    if (ultima !== undefined && sugestao.impacto_ms - ultima.ms <= MESMA_MARCA_MS) {
      ultima.sugestoes.push(sugestao);
    } else {
      marcas.push({ ms: sugestao.impacto_ms, sugestoes: [sugestao] });
    }
  }
  return marcas;
}

/** O que já foi dito da marca, se foi o mesmo de todas as sugestões dela. */
export function jaDito({ sugestoes }: Numerada): SemGolpe | undefined {
  const [primeira, ...outras] = sugestoes.map(({ resposta }) => resposta);
  return (primeira === "nao-golpe" || primeira === "descartar") && outras.every((outra) => outra === primeira)
    ? primeira
    : undefined;
}

/** De que marca é um golpe já salvo; nulo, fora delas. A que a pessoa disse que não foi não o recebe. */
export function marcaDoGolpe(ms: number, marcas: readonly Numerada[]): number | null {
  let melhor: { n: number; distancia: number } | undefined;
  marcas.forEach((marca, n) => {
    const dito = jaDito(marca);
    const distancia = Math.min(...marca.sugestoes.map(({ impacto_ms }) => Math.abs(impacto_ms - ms)));
    const limite = dito === "nao-golpe" ? -1 : dito === "descartar" ? AJUSTADO_MS : PERTO_DA_MARCA_MS;
    if (distancia <= limite && (melhor === undefined || distancia < melhor.distancia)) {
      melhor = { n, distancia };
    }
  });
  return melhor?.n ?? null;
}

export const podeSerOMesmo = (marca: Numerada, golpes: readonly { ms: number; lutador: number }[]) =>
  marca.sugestoes.some((sugestao) =>
    golpes.some(
      ({ ms, lutador }) => lutador === sugestao.lutador && Math.abs(ms - sugestao.impacto_ms) <= MESMO_GOLPE_MS,
    ),
  );
