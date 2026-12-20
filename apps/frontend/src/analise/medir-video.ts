/**
 * Medida de um vídeo sem o motor (F07-06c, #150; decisão EE11): para mandar outro ângulo da sessão, a API pede
 * largura, altura e o fps. O fps é o medido nos tempos dos quadros (ADR 0001), como no processamento, mas sem pose:
 * cada quadro é lido e descartado.
 */
import { Cancelado, medirTempo, type FonteDeQuadros } from "./processar";

export interface Medida {
  largura: number;
  altura: number;
  fps: number | null;
  quadros: number;
}

interface Opcoes {
  /** Tempo do último quadro lido e a duração do vídeo, para o andamento. */
  aoAndar?: (tempoMs: number, duracaoMs: number | null) => void;
  sinal?: AbortSignal;
}

export async function medirVideo(fonte: FonteDeQuadros, { aoAndar = () => undefined, sinal }: Opcoes = {}) {
  const tempos: number[] = [];
  try {
    for (;;) {
      if (sinal?.aborted === true) {
        throw new Cancelado();
      }
      const quadro = await fonte.proximo();
      if (quadro === null) {
        break;
      }
      // O mesmo quadro entregue de novo não conta duas vezes.
      if (tempos.length === 0 || quadro.tempoMs > (tempos.at(-1) ?? -1)) {
        tempos.push(quadro.tempoMs);
        aoAndar(quadro.tempoMs, fonte.duracaoMs);
      }
    }
  } finally {
    fonte.encerrar();
  }
  const medida: Medida = {
    largura: fonte.largura,
    altura: fonte.altura,
    fps: medirTempo(tempos).fps,
    quadros: tempos.length,
  };
  return medida;
}
