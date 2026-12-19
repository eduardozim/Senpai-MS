/**
 * Processamento do vídeo quadro a quadro (F07-05b, #147; decisão DD8). A fonte entrega um quadro por vez, com o
 * tempo dele no vídeo; o motor calcula a pose; nenhum quadro é descartado de propósito. O fps é o medido nos tempos
 * dos quadros (ADR 0001), e as lacunas (intervalos bem maiores que o normal) ficam registradas.
 */
import type { InferResult, Mode, PoseFrameV1 } from "@senpai/browser-engine";

export interface Quadro {
  /** Tempo do quadro no vídeo, em milissegundos. */
  tempoMs: number;
  /** RGBA, `largura × altura × 4` bytes; transferido ao motor. */
  pixels: ArrayBuffer;
}

export interface FonteDeQuadros {
  largura: number;
  altura: number;
  /** `null` quando o vídeo não informa a duração. */
  duracaoMs: number | null;
  /** O próximo quadro, ou `null` no fim do vídeo. */
  proximo(): Promise<Quadro | null>;
  encerrar(): void;
}

export interface PedidoDeQuadro {
  pixels: ArrayBuffer;
  width: number;
  height: number;
  sourceId: string;
  frameIndex: number;
  timestampMs: number;
}

export type Inferir = (pedido: PedidoDeQuadro) => Promise<InferResult>;

export interface Andamento {
  quadros: number;
  comPessoa: number;
  tempoMs: number;
  duracaoMs: number | null;
  modo: Mode | null;
}

export interface Processado {
  quadros: PoseFrameV1[];
  largura: number;
  altura: number;
  comPessoa: number;
  /** Quadros com o mesmo tempo do anterior, que o navegador entregou de novo e não foram analisados. */
  repetidos: number;
  fps: number | null;
  lacunas: number;
}

export class Cancelado extends Error {
  constructor() {
    super("processamento cancelado");
    this.name = "Cancelado";
  }
}

function mediana(valores: number[]): number {
  const ordenados = [...valores].sort((a, b) => a - b);
  const meio = Math.floor(ordenados.length / 2);
  return ordenados.length % 2 === 1
    ? (ordenados[meio] ?? 0)
    : ((ordenados[meio - 1] ?? 0) + (ordenados[meio] ?? 0)) / 2;
}

/** fps medido pela mediana dos intervalos entre quadros e quantas lacunas passam de 1,5 vez essa mediana. */
export function medirTempo(tempos: number[]): { fps: number | null; lacunas: number } {
  const intervalos = tempos.slice(1).map((t, i) => t - (tempos[i] ?? t));
  const positivos = intervalos.filter((d) => d > 0);
  if (positivos.length === 0) {
    return { fps: null, lacunas: 0 };
  }
  const tipico = mediana(positivos);
  return {
    fps: Math.round((1000 / tipico) * 1000) / 1000,
    lacunas: positivos.filter((d) => d > tipico * 1.5).length,
  };
}

interface Opcoes {
  sourceId: string;
  aoAndar?: (andamento: Andamento) => void;
  sinal?: AbortSignal;
}

export async function processar(fonte: FonteDeQuadros, inferir: Inferir, opcoes: Opcoes): Promise<Processado> {
  const { sourceId, aoAndar = () => undefined, sinal } = opcoes;
  const quadros: PoseFrameV1[] = [];
  let comPessoa = 0;
  let repetidos = 0;
  let ultimo = -1;
  // Função, e não o valor: o sinal muda enquanto o código espera o próximo quadro.
  const conferir = () => {
    if (sinal?.aborted === true) {
      throw new Cancelado();
    }
  };
  try {
    for (;;) {
      conferir();
      const quadro = await fonte.proximo();
      if (quadro === null) {
        break;
      }
      conferir();
      // O pose.v1 exige tempo que não volta; o mesmo quadro entregue de novo não é analisado duas vezes.
      if (quadro.tempoMs <= ultimo) {
        repetidos += 1;
        continue;
      }
      ultimo = quadro.tempoMs;
      const resultado = await inferir({
        pixels: quadro.pixels,
        width: fonte.largura,
        height: fonte.altura,
        sourceId,
        frameIndex: quadros.length,
        timestampMs: quadro.tempoMs,
      });
      quadros.push(resultado.frame);
      if (resultado.frame.persons.length > 0) {
        comPessoa += 1;
      }
      aoAndar({
        quadros: quadros.length,
        comPessoa,
        tempoMs: quadro.tempoMs,
        duracaoMs: fonte.duracaoMs,
        modo: resultado.mode,
      });
    }
  } finally {
    fonte.encerrar();
  }
  const { fps, lacunas } = medirTempo(quadros.map((q) => q.timestamp_ms));
  return { quadros, largura: fonte.largura, altura: fonte.altura, comPessoa, repetidos, fps, lacunas };
}
