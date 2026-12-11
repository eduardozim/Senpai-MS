/**
 * Ponto de entrada do Web Worker. Na página:
 * `new Worker(new URL("@senpai/browser-engine/worker", import.meta.url), { type: "module" })`.
 */
import { createOrtRuntime } from "./ortRuntime";
import type { WorkerRequest, WorkerResponse } from "./protocol";
import { createWorkerHandler } from "./workerHandler";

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
