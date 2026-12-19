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

/** O buffer do modelo é transferido ao worker e deixa de valer na página. Em caso de falha, o worker é encerrado. */
export async function abrirMotor(
  modelo: ModeloConfig,
  bytes: ArrayBuffer,
  criarWorker: CriarWorker,
  aoEvento: (evento: EngineEvent) => void,
): Promise<MotorAberto> {
  const worker = criarWorker();
  const cliente = new PoseWorkerClient(worker, aoEvento);
  try {
    const pronto = await cliente.start({ model: bytes, identity: identidade(modelo) });
    return { cliente, pronto };
  } catch (erro) {
    worker.terminate();
    throw erro;
  }
}
