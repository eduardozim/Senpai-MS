import * as ort from "onnxruntime-web";

import { INPUT_NAME, OUTPUT_NAME } from "./constants";
import type { GpuInfo, GpuPreference, Mode, PoseSession, Runtime } from "./engine";

export interface OrtRuntimeOptions {
  /** Onde estão os arquivos .wasm do ONNX Runtime Web (padrão: ao lado do bundle). */
  readonly wasmPaths?: string;
  /** Threads do WebAssembly; com mais de 1, a página precisa de isolamento entre origens. */
  readonly numThreads?: number;
  /** Nível de log do ONNX Runtime; `verbose` mostra em que execution provider cada nó roda (achado P7). */
  readonly logLevel?: LogLevel;
  /**
   * GPU pedida ao navegador (padrão: `high-performance`). É só uma preferência: o navegador e o sistema
   * operacional decidem qual GPU entregam, e o motor registra a que veio.
   */
  readonly gpuPreference?: GpuPreference;
}

export type LogLevel = "verbose" | "info" | "warning" | "error" | "fatal";

/** Severidade da sessão no ONNX Runtime: 0 = verbose ... 4 = fatal. */
const SEVERITY: Record<LogLevel, 0 | 1 | 2 | 3 | 4> = { verbose: 0, info: 1, warning: 2, error: 3, fatal: 4 };

/** O mínimo do WebGPU que o motor consulta, sem depender dos tipos do navegador. */
export interface GpuLike {
  requestAdapter(options?: { powerPreference?: "high-performance" | "low-power" }): Promise<unknown>;
}

type AdapterDescription = Partial<Omit<GpuInfo, "preference">>;

interface AdapterLike {
  readonly info?: AdapterDescription;
}

interface DeviceLike {
  readonly lost?: Promise<{ readonly reason?: string; readonly message?: string }>;
  readonly adapterInfo?: AdapterDescription;
  destroy?(): void;
}

async function currentDevice(): Promise<DeviceLike | undefined> {
  return (await (ort.env.webgpu as { device?: unknown }).device) as DeviceLike | undefined;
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
  if (options.logLevel !== undefined) ort.env.logLevel = options.logLevel;
  const logOptions = options.logLevel === undefined ? {} : { logSeverityLevel: SEVERITY[options.logLevel] };
  const preference = options.gpuPreference ?? "high-performance";
  let adapter: AdapterLike | null = null;

  return {
    async webgpuUnavailableReason() {
      if (gpu === undefined) return "navigator.gpu ausente: navegador sem WebGPU";
      try {
        const found = await gpu.requestAdapter(preference === "default" ? undefined : { powerPreference: preference });
        if (!found) return "nenhum adaptador WebGPU disponível";
        adapter = found;
        // O ONNX Runtime usa este adaptador (com os limites que ele mesmo pede) na primeira sessão WebGPU.
        (ort.env.webgpu as { adapter?: unknown }).adapter = found;
        return null;
      } catch (err) {
        return `requestAdapter falhou: ${message(err)}`;
      }
    },

    async createSession(model: Uint8Array, mode: Mode): Promise<PoseSession> {
      const session = await ort.InferenceSession.create(model, {
        executionProviders: [PROVIDER[mode]],
        ...logOptions,
      });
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

    async gpuInfo() {
      // O dispositivo diz qual adaptador o criou (`GPUDevice.adapterInfo`); sem isso, vale o adaptador pedido.
      const info = (await currentDevice())?.adapterInfo ?? adapter?.info;
      if (info === undefined) return null;
      return {
        preference,
        vendor: info.vendor ?? "",
        architecture: info.architecture ?? "",
        device: info.device ?? "",
        description: info.description ?? "",
      };
    },

    async watchDeviceLoss() {
      const device = await currentDevice();
      if (device?.lost === undefined) throw new Error("o ONNX Runtime não expôs o dispositivo WebGPU");
      const info = await device.lost;
      return `${info.reason ?? "unknown"}: ${info.message ?? ""}`.trim();
    },

    async destroyDevice() {
      const device = await currentDevice();
      if (device?.destroy === undefined) throw new Error("o ONNX Runtime não expôs o dispositivo WebGPU");
      device.destroy();
    },
  };
}
