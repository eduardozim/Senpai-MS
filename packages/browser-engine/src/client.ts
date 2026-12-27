import type { EngineEvent, FrameInput, GpuInfo, InferResult, Mode, ModelIdentity } from "./engine";
import type { OrtRuntimeOptions } from "./ortRuntime";
import type { WorkerRequest, WorkerResponse } from "./protocol";

/** O mínimo de um `Worker` que o cliente usa. */
export interface WorkerLike {
  onmessage: ((ev: { data: WorkerResponse }) => void) | null;
  postMessage(msg: WorkerRequest, transfer?: Transferable[]): void;
  terminate(): void;
}

export interface InitOptions {
  readonly model: ArrayBuffer;
  readonly identity: ModelIdentity;
  readonly prefer?: Mode;
  readonly rect?: boolean;
  readonly runtime?: OrtRuntimeOptions;
}

export interface Ready {
  readonly mode: Mode;
  readonly fallbackReason: string | null;
  /** A GPU usada no WebGPU; `null` na CPU ou se o navegador não informou. */
  readonly gpu: GpuInfo | null;
}

interface Pending<T> {
  resolve(value: T): void;
  reject(err: Error): void;
}

/** Lado da página: conversa com o motor no Web Worker por promessas. */
export class PoseWorkerClient {
  private nextId = 1;
  private init: Pending<Ready> | null = null;
  private dispose: Pending<undefined> | null = null;
  private diagnostic: Pending<string> | null = null;
  private readonly pending = new Map<number, Pending<InferResult>>();

  constructor(
    private readonly worker: WorkerLike,
    private readonly onEvent?: (event: EngineEvent) => void,
  ) {
    worker.onmessage = (ev) => {
      this.receive(ev.data);
    };
  }

  private receive(msg: WorkerResponse): void {
    switch (msg.type) {
      case "ready":
        this.init?.resolve({ mode: msg.mode, fallbackReason: msg.fallbackReason, gpu: msg.gpu });
        this.init = null;
        return;
      case "event":
        this.onEvent?.(msg.event);
        return;
      case "result":
        this.pending.get(msg.id)?.resolve(msg.result);
        this.pending.delete(msg.id);
        return;
      case "error": {
        const err = new Error(msg.message);
        if (msg.id === null) {
          this.init?.reject(err);
          this.init = null;
        } else {
          this.pending.get(msg.id)?.reject(err);
          this.pending.delete(msg.id);
        }
        return;
      }
      case "disposed":
        this.dispose?.resolve(undefined);
        this.dispose = null;
        return;
      case "diagnostic":
        if (msg.ok) this.diagnostic?.resolve(msg.message);
        else this.diagnostic?.reject(new Error(msg.message));
        this.diagnostic = null;
        return;
    }
  }

  /** Abre o modelo no worker. O buffer do modelo é transferido e deixa de valer na página. */
  start(options: InitOptions): Promise<Ready> {
    if (this.init !== null) return Promise.reject(new Error("início já em andamento"));
    return new Promise<Ready>((resolve, reject) => {
      this.init = { resolve, reject };
      this.worker.postMessage({ type: "init", ...options }, [options.model]);
    });
  }

  /** Envia um quadro RGBA. O buffer dos pixels é transferido e deixa de valer na página. */
  infer(frame: Omit<FrameInput, "pixels"> & { readonly pixels: ArrayBuffer }): Promise<InferResult> {
    const id = this.nextId++;
    return new Promise<InferResult>((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.worker.postMessage({ type: "infer", id, ...frame }, [frame.pixels]);
    });
  }

  /** Só diagnóstico: destrói o dispositivo WebGPU no worker para testar o fallback. */
  simulateDeviceLoss(): Promise<string> {
    if (this.diagnostic !== null) return Promise.reject(new Error("diagnóstico já em andamento"));
    return new Promise<string>((resolve, reject) => {
      this.diagnostic = { resolve, reject };
      this.worker.postMessage({ type: "simulate-device-loss" });
    });
  }

  /**
   * Libera a sessão e encerra o worker; pedidos pendentes são rejeitados. Um worker preso não responde: depois de
   * `timeoutMs`, ele é encerrado à força.
   */
  async close(timeoutMs = 3_000): Promise<void> {
    let timer: ReturnType<typeof setTimeout> | undefined;
    await new Promise<undefined>((resolve, reject) => {
      this.dispose = { resolve, reject };
      timer = setTimeout(() => {
        resolve(undefined);
      }, timeoutMs);
      this.worker.postMessage({ type: "dispose" });
    }).finally(() => {
      clearTimeout(timer);
    });
    for (const p of this.pending.values()) p.reject(new Error("motor encerrado"));
    this.pending.clear();
    this.worker.terminate();
  }
}
