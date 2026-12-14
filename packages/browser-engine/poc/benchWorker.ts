/**
 * Worker do benchmark (F04-05, #76): o mesmo motor de `src/worker.ts`, com o console repassado à página
 * para conferir o P7. A ordem dos imports importa: o console é trocado antes de o motor carregar.
 */
import "./consoleTap";
import { createOrtRuntime } from "../src/ortRuntime";
import type { WorkerRequest, WorkerResponse } from "../src/protocol";
import { createWorkerHandler } from "../src/workerHandler";

interface WorkerScope {
  onmessage: ((ev: MessageEvent<WorkerRequest>) => void) | null;
  postMessage(msg: WorkerResponse): void;
}

const scope = self as unknown as WorkerScope;
const handle = createWorkerHandler((msg) => {
  scope.postMessage(msg);
}, createOrtRuntime);

scope.onmessage = (ev) => {
  void handle(ev.data);
};
