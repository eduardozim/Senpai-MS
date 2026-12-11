import type { EngineEvent, GpuInfo, InferResult, Mode, ModelIdentity } from "./engine";
import type { OrtRuntimeOptions } from "./ortRuntime";

/** Mensagens da página para o Web Worker. */
export type WorkerRequest =
  | {
      readonly type: "init";
      readonly model: ArrayBuffer;
      readonly identity: ModelIdentity;
      readonly prefer?: Mode;
      readonly rect?: boolean;
      readonly runtime?: OrtRuntimeOptions;
    }
  | {
      readonly type: "infer";
      readonly id: number;
      /** RGBA; o buffer é transferido para o worker. */
      readonly pixels: ArrayBuffer;
      readonly width: number;
      readonly height: number;
      readonly sourceId: string;
      readonly frameIndex: number;
      readonly timestampMs: number;
    }
  | { readonly type: "dispose" }
  /** Só diagnóstico (página da POC). */
  | { readonly type: "simulate-device-loss" };

/** Mensagens do Web Worker para a página. */
export type WorkerResponse =
  | {
      readonly type: "ready";
      readonly mode: Mode;
      readonly fallbackReason: string | null;
      readonly gpu: GpuInfo | null;
    }
  | { readonly type: "event"; readonly event: EngineEvent }
  | { readonly type: "result"; readonly id: number; readonly result: InferResult }
  | { readonly type: "error"; readonly id: number | null; readonly message: string }
  | { readonly type: "disposed" }
  | { readonly type: "diagnostic"; readonly ok: boolean; readonly message: string };
