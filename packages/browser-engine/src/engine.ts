import { CONF, IMGSZ, IOU, MAX_DET } from "./constants";
import { decode } from "./decode";
import { checkFrameMeta, type PoseFrameV1, type PoseModel, toPoseFrame } from "./poseFrame";
import type { PixelData } from "./resize";
import { preprocess } from "./tensor";

/** Modos do produto (ADR 0006): WebGPU e, sem ele, CPU por WebAssembly. */
export type Mode = "webgpu" | "cpu";

export interface RunOutput {
  readonly data: Float32Array;
  readonly dims: readonly number[];
}

/** Uma sessão do modelo aberta num modo. */
export interface PoseSession {
  run(input: Float32Array, height: number, width: number): Promise<RunOutput>;
  release(): Promise<void>;
}

/** Preferência de GPU pedida ao navegador; ele (e o sistema operacional) decide qual entrega. */
export type GpuPreference = "high-performance" | "low-power" | "default";

/** A GPU que o WebGPU entregou, como o navegador a descreve (campos vazios quando ele oculta). */
export interface GpuInfo {
  readonly preference: GpuPreference;
  readonly vendor: string;
  readonly architecture: string;
  readonly device: string;
  readonly description: string;
}

/** O que o motor precisa do ONNX Runtime; `ortRuntime.ts` é a implementação real. */
export interface Runtime {
  /** `null` se o WebGPU pode ser tentado; senão, o motivo de não estar disponível. */
  webgpuUnavailableReason(): Promise<string | null>;
  createSession(model: Uint8Array, mode: Mode): Promise<PoseSession>;
  /** Depois de abrir uma sessão WebGPU: a GPU realmente usada. */
  gpuInfo?(): Promise<GpuInfo | null>;
  /** Depois de abrir uma sessão WebGPU: resolve com o motivo quando o dispositivo se perde. */
  watchDeviceLoss(): Promise<string>;
  /** Só diagnóstico (página da POC): destrói o dispositivo WebGPU para testar o fallback. */
  destroyDevice?(): Promise<void>;
}

export type EngineEvent =
  | { readonly type: "fallback"; readonly from: "webgpu"; readonly to: "cpu"; readonly reason: string }
  | { readonly type: "device-lost"; readonly reason: string }
  | { readonly type: "warning"; readonly reason: string }
  | { readonly type: "failed"; readonly reason: string };

export interface ModelIdentity {
  readonly name: string;
  /** SHA-256 do arquivo .onnx (bloco `exports.onnx` do manifest.json). */
  readonly weightsSha256: string;
  /** Parâmetros extras registrados no `pose.v1` (por exemplo, o SHA-256 do .pt de origem). */
  readonly params?: Readonly<Record<string, number | string | boolean>>;
}

export interface EngineOptions {
  readonly model: Uint8Array;
  readonly identity: ModelIdentity;
  readonly runtime: Runtime;
  /** Padrão: WebGPU. `cpu` é escolha explícita e não conta como fallback. */
  readonly prefer?: Mode;
  /** Padrão: true, o retângulo mínimo do ai-engine. */
  readonly rect?: boolean;
  readonly onEvent?: (event: EngineEvent) => void;
}

export interface FrameInput {
  /** RGBA, como o `ImageData` do navegador. */
  readonly pixels: PixelData;
  readonly width: number;
  readonly height: number;
  readonly sourceId: string;
  readonly frameIndex: number;
  readonly timestampMs: number;
}

export interface InferResult {
  readonly frame: PoseFrameV1;
  readonly mode: Mode;
  readonly timings: { readonly preprocessMs: number; readonly inferenceMs: number; readonly postprocessMs: number };
}

export type EngineState = "ready" | "failed" | "disposed";

export class EngineError extends Error {
  override readonly name = "EngineError";
}

function message(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

/**
 * Motor de pose: abre o modelo no WebGPU ou, sem ele, na CPU, e informa o modo e o motivo. Se o
 * dispositivo WebGPU se perde, avisa (`device-lost` e `fallback`) e passa para a CPU antes do próximo
 * quadro; nada troca de modo sem evento. Se a CPU também falha, o motor fica em `failed` e cada chamada
 * lança o erro.
 */
export class PoseEngine {
  private session: PoseSession | null = null;
  private currentMode: Mode = "cpu";
  private reason: string | null = null;
  private failure: string | null = null;
  private disposed = false;
  private switching: Promise<void> | null = null;
  /** Rejeita quando o dispositivo WebGPU se perde: encerra a inferência que ficaria presa nele. */
  private lostSignal: Promise<never> | null = null;
  private gpuInfo: GpuInfo | null = null;
  private queue: Promise<unknown> = Promise.resolve();

  private constructor(private readonly options: EngineOptions) {}

  static async create(options: EngineOptions): Promise<PoseEngine> {
    const engine = new PoseEngine(options);
    await engine.init();
    return engine;
  }

  get mode(): Mode {
    return this.currentMode;
  }

  /** Por que o motor não está no WebGPU, ou `null` se está nele ou se a CPU foi pedida. */
  get fallbackReason(): string | null {
    return this.reason;
  }

  /** A GPU usada enquanto o motor está no WebGPU; `null` na CPU ou se o navegador não informou. */
  get gpu(): GpuInfo | null {
    return this.currentMode === "webgpu" ? this.gpuInfo : null;
  }

  get state(): EngineState {
    if (this.disposed) return "disposed";
    return this.failure === null ? "ready" : "failed";
  }

  private emit(event: EngineEvent): void {
    this.options.onEvent?.(event);
  }

  private async init(): Promise<void> {
    const { runtime, model, prefer = "webgpu" } = this.options;
    if (prefer === "webgpu") {
      let reason = await runtime.webgpuUnavailableReason();
      if (reason === null) {
        try {
          this.session = await runtime.createSession(model, "webgpu");
          this.currentMode = "webgpu";
          this.watch();
          await this.readGpuInfo();
          return;
        } catch (err) {
          reason = `falha ao abrir o modelo no WebGPU: ${message(err)}`;
        }
      }
      this.reason = reason;
      this.emit({ type: "fallback", from: "webgpu", to: "cpu", reason });
    }
    await this.openCpu();
  }

  private async openCpu(): Promise<void> {
    try {
      this.session = await this.options.runtime.createSession(this.options.model, "cpu");
      this.currentMode = "cpu";
    } catch (err) {
      this.session = null;
      this.failure = `falha ao abrir o modelo na CPU: ${message(err)}`;
      this.emit({ type: "failed", reason: this.failure });
      throw new EngineError(this.failure);
    }
  }

  private async readGpuInfo(): Promise<void> {
    const runtime = this.options.runtime;
    if (runtime.gpuInfo === undefined) return;
    try {
      this.gpuInfo = await runtime.gpuInfo();
    } catch (err) {
      this.emit({ type: "warning", reason: `GPU usada não identificada: ${message(err)}` });
    }
  }

  private watch(): void {
    const loss = this.options.runtime.watchDeviceLoss();
    loss.then(
      (reason) => {
        if (this.disposed || this.currentMode !== "webgpu") return;
        this.switching = this.onDeviceLost(reason).catch(() => undefined); // a falha fica em `failure`
      },
      (err: unknown) => {
        this.emit({ type: "warning", reason: `perda do dispositivo WebGPU não monitorada: ${message(err)}` });
      },
    );
    // Registrado depois do tratador acima: quando a inferência presa é encerrada, `switching` já existe.
    this.lostSignal = loss.then(
      (reason) => Promise.reject(new Error(`dispositivo WebGPU perdido durante a inferência: ${reason}`)),
      () => new Promise<never>(() => undefined),
    );
    this.lostSignal.catch(() => undefined);
  }

  private async onDeviceLost(reason: string): Promise<void> {
    this.emit({ type: "device-lost", reason });
    const old = this.session;
    this.session = null;
    // Sem esperar: a liberação da sessão de um dispositivo perdido pode ficar presa ou falhar.
    void Promise.resolve()
      .then(() => old?.release())
      .catch(() => undefined);
    this.reason = `dispositivo WebGPU perdido: ${reason}`;
    this.emit({ type: "fallback", from: "webgpu", to: "cpu", reason: this.reason });
    await this.openCpu();
  }

  private model(): PoseModel {
    const { identity, rect = true } = this.options;
    const gpu = this.gpu;
    const gpuParams =
      gpu === null
        ? {}
        : { gpu_preference: gpu.preference, gpu: [gpu.vendor, gpu.architecture].filter((s) => s !== "").join("/") };
    return {
      name: identity.name,
      weights_sha256: identity.weightsSha256,
      runtime: this.currentMode,
      precision: "fp32",
      params: {
        ...identity.params,
        format: "onnx",
        imgsz: IMGSZ,
        conf: CONF,
        iou: IOU,
        max_det: MAX_DET,
        rect,
        ...gpuParams,
      },
    };
  }

  /** Um quadro por vez: chamadas simultâneas esperam na fila (a sessão do ONNX Runtime não é reentrante). */
  infer(input: FrameInput): Promise<InferResult> {
    const result = this.queue.then(() => this.inferNow(input));
    this.queue = result.catch(() => undefined);
    return result;
  }

  private async inferNow(input: FrameInput): Promise<InferResult> {
    if (this.switching) await this.switching;
    if (this.disposed) throw new EngineError("motor encerrado");
    if (this.failure !== null) throw new EngineError(this.failure);
    const session = this.session;
    if (session === null) throw new EngineError("sessão indisponível");
    const mode = this.currentMode;
    const model = this.model();
    checkFrameMeta(model, input.sourceId, input.frameIndex, input.timestampMs);

    const t0 = performance.now();
    const { tensor, geo } = preprocess(input.pixels, input.width, input.height, this.options.rect ?? true);
    const t1 = performance.now();
    let out: RunOutput;
    try {
      const run = session.run(tensor, geo.inH, geo.inW);
      out = await (mode === "webgpu" && this.lostSignal !== null ? Promise.race([run, this.lostSignal]) : run);
    } catch (err) {
      throw new EngineError(`falha na inferência (${mode}): ${message(err)}`);
    }
    const t2 = performance.now();
    const frame = toPoseFrame(
      decode(out.data, out.dims, geo),
      geo,
      model,
      input.sourceId,
      input.frameIndex,
      input.timestampMs,
    );
    const t3 = performance.now();
    return {
      frame,
      mode,
      timings: { preprocessMs: t1 - t0, inferenceMs: t2 - t1, postprocessMs: t3 - t2 },
    };
  }

  /**
   * Só diagnóstico: destrói o dispositivo WebGPU de propósito. O motor reage como numa perda real
   * (`device-lost`, `fallback` e CPU no quadro seguinte).
   */
  async simulateDeviceLoss(): Promise<void> {
    if (this.disposed || this.failure !== null) throw new EngineError("motor indisponível");
    if (this.currentMode !== "webgpu") throw new EngineError("só é possível simular a perda no modo WebGPU");
    const runtime = this.options.runtime;
    if (runtime.destroyDevice === undefined) throw new EngineError("o runtime não oferece a simulação de perda");
    await runtime.destroyDevice();
  }

  async dispose(): Promise<void> {
    if (this.disposed) return;
    this.disposed = true;
    await this.queue;
    if (this.switching) await this.switching;
    const session = this.session;
    this.session = null;
    await session?.release();
  }
}
