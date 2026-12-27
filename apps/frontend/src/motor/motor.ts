/**
 * Abre o motor de pose num Web Worker (F07-05a, #147; decisão DD5). O modo (WebGPU ou CPU), a GPU e o motivo do
 * fallback vêm do motor e vão para a tela; a escolha entre WebGPU e CPU é do motor, não da página.
 */
import {
  PoseWorkerClient,
  type EngineEvent,
  type ModelIdentity,
  type Ready,
  type WorkerLike,
} from "@senpai/browser-engine";

import type { ModeloConfig } from "../config";

export type CriarWorker = () => WorkerLike;

export function identidade(modelo: ModeloConfig): ModelIdentity {
  return modelo.origemSha256 === null
    ? { name: modelo.nome, weightsSha256: modelo.sha256 }
    : { name: modelo.nome, weightsSha256: modelo.sha256, params: { source_sha256: modelo.origemSha256 } };
}

export interface MotorAberto {
  cliente: PoseWorkerClient;
  pronto: Ready;
}

/**
 * Limite para abrir o modelo e fazer o primeiro cálculo de um motor (#268; MT1). O normal é de 2 a 4 s; já foi visto
 * parado por mais de 90 s, sem causa conhecida.
 */
export const LIMITE_ABERTURA_MS = 30_000;
/** A partir daqui, a tela diz que está demorando mais que o normal. */
export const DEMORA_MS = 10_000;

/** O motor não respondeu dentro do limite. */
export class MotorParado extends Error {
  constructor(limiteMs: number) {
    super(`sem resposta em ${String(limiteMs / 1000)} s`);
    this.name = "MotorParado";
  }
}

/** O formato não importa: depois do primeiro cálculo, outro tamanho de imagem não custa de novo. */
const AQUECIMENTO = { width: 1280, height: 720 };

/**
 * O primeiro cálculo na GPU leva cerca de 2 s, porque compila os programas dela. Cada motor calcula uma imagem vazia ao
 * abrir; sem isso, a luta ao vivo começava com uma falta que parecia da câmera (#253).
 */
async function aquecer(motor: MotorAberto): Promise<MotorAberto> {
  const { width, height } = AQUECIMENTO;
  const { mode } = await motor.cliente.infer({
    pixels: new ArrayBuffer(width * height * 4),
    width,
    height,
    sourceId: "aquecimento",
    frameIndex: 0,
    timestampMs: 0,
  });
  // O motor pode ter trocado a GPU pela CPU neste cálculo: quem abre precisa saber o modo que ficou.
  return mode === motor.pronto.mode
    ? motor
    : { ...motor, pronto: { mode, gpu: null, fallbackReason: "a GPU falhou no primeiro cálculo" } };
}

/**
 * Abre o modelo e faz o primeiro cálculo. O buffer do modelo é transferido ao worker e deixa de valer na página. Se algo
 * falha ou passa do limite, o worker é encerrado à força: preso, ele não responderia a um pedido para fechar (MT2).
 */
export async function abrirMotor(
  modelo: ModeloConfig,
  bytes: ArrayBuffer,
  criarWorker: CriarWorker,
  aoEvento: (evento: EngineEvent) => void,
  limiteMs = LIMITE_ABERTURA_MS,
): Promise<MotorAberto> {
  const worker = criarWorker();
  const cliente = new PoseWorkerClient(worker, aoEvento);
  let relogio: ReturnType<typeof setTimeout> | undefined;
  const limite = new Promise<never>((_, rejeitar) => {
    relogio = setTimeout(() => {
      rejeitar(new MotorParado(limiteMs));
    }, limiteMs);
  });
  try {
    const abertura = cliente
      .start({ model: bytes, identity: identidade(modelo) })
      .then((pronto) => aquecer({ cliente, pronto }));
    return await Promise.race([abertura, limite]);
  } catch (erro) {
    worker.terminate();
    throw erro;
  } finally {
    clearTimeout(relogio);
  }
}

/** A falha a mostrar quando a abertura não deu certo. */
export const falhaDaAbertura = (erro: unknown) => (erro instanceof MotorParado ? "parado" : "abertura");
