import { PoseEngine, type Runtime } from "./engine";
import type { OrtRuntimeOptions } from "./ortRuntime";
import type { WorkerRequest, WorkerResponse } from "./protocol";

function message(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

/** Lógica do Web Worker, separada do escopo global para poder ser testada. */
export function createWorkerHandler(
  post: (msg: WorkerResponse) => void,
  makeRuntime: (options: OrtRuntimeOptions) => Runtime,
): (msg: WorkerRequest) => Promise<void> {
  let engine: PoseEngine | null = null;

  return async (msg) => {
    switch (msg.type) {
      case "init": {
        if (engine !== null) {
          post({ type: "error", id: null, message: "motor já iniciado" });
          return;
        }
        try {
          engine = await PoseEngine.create({
            model: new Uint8Array(msg.model),
            identity: msg.identity,
            runtime: makeRuntime(msg.runtime ?? {}),
            ...(msg.prefer === undefined ? {} : { prefer: msg.prefer }),
            ...(msg.rect === undefined ? {} : { rect: msg.rect }),
            onEvent: (event) => {
              post({ type: "event", event });
            },
          });
          post({ type: "ready", mode: engine.mode, fallbackReason: engine.fallbackReason, gpu: engine.gpu });
        } catch (err) {
          post({ type: "error", id: null, message: message(err) });
        }
        return;
      }
      case "infer": {
        if (engine === null) {
          post({ type: "error", id: msg.id, message: "motor não iniciado" });
          return;
        }
        try {
          const result = await engine.infer({
            pixels: new Uint8ClampedArray(msg.pixels),
            width: msg.width,
            height: msg.height,
            sourceId: msg.sourceId,
            frameIndex: msg.frameIndex,
            timestampMs: msg.timestampMs,
          });
          post({ type: "result", id: msg.id, result });
        } catch (err) {
          post({ type: "error", id: msg.id, message: message(err) });
        }
        return;
      }
      case "simulate-device-loss": {
        if (engine === null) {
          post({ type: "diagnostic", ok: false, message: "motor não iniciado" });
          return;
        }
        try {
          await engine.simulateDeviceLoss();
          post({ type: "diagnostic", ok: true, message: "dispositivo WebGPU destruído" });
        } catch (err) {
          post({ type: "diagnostic", ok: false, message: message(err) });
        }
        return;
      }
      case "dispose": {
        await engine?.dispose();
        engine = null;
        post({ type: "disposed" });
        return;
      }
    }
  };
}
