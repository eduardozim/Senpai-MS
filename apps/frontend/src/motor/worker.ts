/**
 * O Web Worker real do motor. Fica à parte para os testes trocarem só este módulo: o jsdom não roda workers nem o
 * ONNX Runtime. O `?worker` do Vite empacota o worker com as dependências dele.
 */
import type { WorkerLike } from "@senpai/browser-engine";
import WorkerDoMotor from "@senpai/browser-engine/worker?worker";

import type { CriarWorker } from "./motor";

export const criarWorker: CriarWorker = () => new WorkerDoMotor() as unknown as WorkerLike;
