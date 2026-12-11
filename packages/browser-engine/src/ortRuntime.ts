import * as ort from "onnxruntime-web";

import { INPUT_NAME, OUTPUT_NAME } from "./constants";
import type { Mode, PoseSession, Runtime } from "./engine";

export interface OrtRuntimeOptions {
  /** Onde estão os arquivos .wasm do ONNX Runtime Web (padrão: ao lado do bundle). */
  readonly wasmPaths?: string;
  /** Threads do WebAssembly; com mais de 1, a página precisa de isolamento entre origens. */
  readonly numThreads?: number;
}

/** O mínimo do WebGPU que o motor consulta, sem depender dos tipos do navegador. */
export interface GpuLike {
  requestAdapter(): Promise<unknown>;
}

interface DeviceLike {
  readonly lost?: Promise<{ readonly reason?: string; readonly message?: string }>;
}

function message(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

const PROVIDER: Record<Mode, string> = { webgpu: "webgpu", cpu: "wasm" };

/**
 * Implementação real do `Runtime` com o ONNX Runtime Web. Cada sessão usa um só execution provider; a
 * escolha entre WebGPU e CPU é do motor, que registra o motivo.
 */
export function createOrtRuntime(
  options: OrtRuntimeOptions = {},
  gpu: GpuLike | undefined = (globalThis.navigator as { gpu?: GpuLike } | undefined)?.gpu,
): Runtime {
  if (options.wasmPaths !== undefined) ort.env.wasm.wasmPaths = options.wasmPaths;
  if (options.numThreads !== undefined) ort.env.wasm.numThreads = options.numThreads;

  return {
    async webgpuUnavailableReason() {
      if (gpu === undefined) return "navigator.gpu ausente: navegador sem WebGPU";
      try {
        const adapter = await gpu.requestAdapter();
        return adapter ? null : "nenhum adaptador WebGPU disponível";
      } catch (err) {
        return `requestAdapter falhou: ${message(err)}`;
      }
    },

    async createSession(model: Uint8Array, mode: Mode): Promise<PoseSession> {
      const session = await ort.InferenceSession.create(model, { executionProviders: [PROVIDER[mode]] });
      return {
        async run(input, height, width) {
          const feeds = { [INPUT_NAME]: new ort.Tensor("float32", input, [1, 3, height, width]) };
          const results = await session.run(feeds);
          const out = results[OUTPUT_NAME] as (typeof results)[string] | undefined;
          if (out === undefined) throw new Error(`saída ${OUTPUT_NAME} ausente`);
          if (out.type !== "float32" || !(out.data instanceof Float32Array)) {
            throw new Error(`saída ${OUTPUT_NAME} com tipo ${out.type}, esperado float32`);
          }
          return { data: out.data, dims: out.dims };
        },
        release: () => session.release(),
      };
    },

    async watchDeviceLoss() {
      const device = (await (ort.env.webgpu as { device?: unknown }).device) as DeviceLike | undefined;
      if (device?.lost === undefined) throw new Error("o ONNX Runtime não expôs o dispositivo WebGPU");
      const info = await device.lost;
      return `${info.reason ?? "unknown"}: ${info.message ?? ""}`.trim();
    },
  };
}
