import type { components } from "../api/esquema";

/**
 * Dados do painel (F07-07c, #154; decisão FF6), tirados do histórico. São contagens e notas como vieram, sem média
 * nem placar: o painel mostra o que cada análise disse, em ordem de tempo.
 */

export type ItemHistorico = components["schemas"]["HistoricoItem"];

/** Até onde o painel olha: uma página da API, as análises mais recentes do período. */
export const LIMITE_PAINEL = 100;
/** Pontos mínimos para mostrar uma tendência; abaixo disso, "dados insuficientes". */
export const MINIMO_PONTOS = 2;

export const VEREDITOS = ["VALIDO", "INVALIDO", "INCONCLUSIVO", "INDETERMINADO"] as const;
export type VereditoPainel = (typeof VEREDITOS)[number];

export const MEDIDAS_TREINO = ["geral", "movimentacao", "precisao", "constancia"] as const;
export type MedidaTreino = (typeof MEDIDAS_TREINO)[number];

export interface PontoLuta {
  analiseId: string;
  criadaEm: string;
  /** O lado do kendoca, quando ele disse (#194): a contagem é só desse lado. `null`: os dois lados somados. */
  lado: "AKA" | "SHIRO" | null;
  /** Golpes por veredito, do lado do kendoca ou, sem o lado, os dois somados. */
  contagem: Record<VereditoPainel, number>;
  total: number;
}

export interface PontoTreino {
  analiseId: string;
  criadaEm: string;
  /** Nota de 0 a 100, ou `null` quando a análise não mediu. */
  valor: number | null;
}

export interface DadosPainel {
  lutas: PontoLuta[];
  treinos: Record<MedidaTreino, PontoTreino[]>;
  /** Treinos com um só praticante, os que entram nos gráficos. */
  treinosComUm: number;
  /** Treinos com mais de um praticante (ou nenhum): contados, mas fora dos gráficos. */
  treinosFora: number;
  totalTreinos: number;
  /** Golpes avaliados nas lutas (válidos, inválidos e inconclusivos), contados como cada ponto. */
  golpesAvaliados: number;
  /** Lutas com o lado do kendoca informado, que contam só os golpes dele. */
  lutasComLado: number;
  /** A página veio cheia: pode haver análises mais antigas no período. */
  talvezMais: boolean;
}

const numero = (valor: unknown) => (typeof valor === "number" && Number.isFinite(valor) ? valor : 0);
const nota = (valor: number | null | undefined) => (typeof valor === "number" && Number.isFinite(valor) ? valor : null);

/** Monta as séries, da análise mais antiga para a mais nova (a API devolve da mais nova para a mais antiga). */
export function montarPainel(itens: ItemHistorico[]): DadosPainel {
  const ordem = [...itens].reverse();
  const lutas: PontoLuta[] = [];
  const treinos: Record<MedidaTreino, PontoTreino[]> = { geral: [], movimentacao: [], precisao: [], constancia: [] };
  let treinosFora = 0;
  let totalTreinos = 0;
  for (const item of ordem) {
    // A fundida é a luta de vários ângulos, contada uma vez (F08-05b, #221; R4).
    if (item.esquema === "match-analysis.v1" || item.esquema === "fused-match-analysis.v1") {
      const lado = item.lado ?? null;
      const doLado = lado === null ? undefined : item.contagem_por_lado?.[lado];
      const bruto: Partial<Record<string, number>> = doLado ?? item.contagem ?? {};
      const contagem = {
        VALIDO: numero(bruto.VALIDO),
        INVALIDO: numero(bruto.INVALIDO),
        INCONCLUSIVO: numero(bruto.INCONCLUSIVO),
        INDETERMINADO: numero(bruto.INDETERMINADO),
      };
      lutas.push({
        analiseId: item.analise_id,
        criadaEm: item.criada_em,
        lado: doLado === undefined ? null : lado,
        contagem,
        total: contagem.VALIDO + contagem.INVALIDO + contagem.INCONCLUSIVO + contagem.INDETERMINADO,
      });
      continue;
    }
    totalTreinos += 1;
    const notas = item.treino ?? [];
    if (notas.length !== 1) {
      treinosFora += 1;
      continue;
    }
    const [unica] = notas;
    const ponto = (valor: number | null | undefined): PontoTreino => ({
      analiseId: item.analise_id,
      criadaEm: item.criada_em,
      valor: nota(valor),
    });
    treinos.geral.push(ponto(unica.overall));
    treinos.movimentacao.push(ponto(unica.pilares.movimentacao));
    treinos.precisao.push(ponto(unica.pilares.precisao));
    treinos.constancia.push(ponto(unica.pilares.constancia));
  }
  return {
    lutas,
    treinos,
    treinosComUm: totalTreinos - treinosFora,
    treinosFora,
    totalTreinos,
    golpesAvaliados: lutas.reduce(
      (soma, l) => soma + l.contagem.VALIDO + l.contagem.INVALIDO + l.contagem.INCONCLUSIVO,
      0,
    ),
    lutasComLado: lutas.filter((l) => l.lado !== null).length,
    talvezMais: itens.length >= LIMITE_PAINEL,
  };
}

/** Quantos pontos da série têm valor medido. */
export const medidos = (serie: PontoTreino[]) => serie.filter((p) => p.valor !== null).length;

/** Trechos contínuos da linha: um ponto sem medida interrompe a linha (nunca é tratado como zero). */
export function trechos(serie: PontoTreino[]): { indice: number; valor: number }[][] {
  const saida: { indice: number; valor: number }[][] = [];
  let atual: { indice: number; valor: number }[] = [];
  serie.forEach((ponto, indice) => {
    if (ponto.valor === null) {
      if (atual.length > 0) {
        saida.push(atual);
      }
      atual = [];
      return;
    }
    atual.push({ indice, valor: ponto.valor });
  });
  if (atual.length > 0) {
    saida.push(atual);
  }
  return saida;
}

/** Topo do eixo das lutas: um número redondo acima do maior total (1, 2, 5, 10, 20, 50...). */
export function topoDoEixo(maximo: number): number {
  if (maximo <= 1) {
    return 1;
  }
  let passo = 1;
  for (;;) {
    for (const fator of [1, 2, 5]) {
      if (passo * fator >= maximo) {
        return passo * fator;
      }
    }
    passo *= 10;
  }
}
