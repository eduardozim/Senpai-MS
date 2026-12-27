import { describe, expect, it } from "vitest";

import { PoseWorkerClient, type WorkerLike } from "../src/client";
import { CHANNELS } from "../src/constants";
import type { Mode, Runtime } from "../src/engine";
import type { WorkerRequest, WorkerResponse } from "../src/protocol";
import { createWorkerHandler } from "../src/workerHandler";

const identity = { name: "yolo26n-pose", weightsSha256: "c".repeat(64) };

function runtime(opts: { webgpu?: boolean; failCpu?: boolean; failRun?: boolean } = {}): Runtime {
  return {
    webgpuUnavailableReason: () => Promise.resolve(opts.webgpu === false ? "sem WebGPU" : null),
    createSession: (_m: Uint8Array, mode: Mode) =>
      mode === "cpu" && opts.failCpu
        ? Promise.reject(new Error("wasm ausente"))
        : Promise.resolve({
            run: () =>
              opts.failRun
                ? Promise.reject(new Error("falhou"))
                : Promise.resolve({ data: new Float32Array(CHANNELS), dims: [1, CHANNELS, 1] }),
            release: () => Promise.resolve(),
          }),
    watchDeviceLoss: () => new Promise<string>(() => undefined),
  };
}

const infer = (id: number): WorkerRequest => ({
  type: "infer",
  id,
  pixels: new ArrayBuffer(4 * 4 * 4),
  width: 4,
  height: 4,
  sourceId: "s",
  frameIndex: id,
  timestampMs: 0,
});

describe("handler do worker", () => {
  it("init, infer e dispose", async () => {
    const out: WorkerResponse[] = [];
    const handle = createWorkerHandler(
      (m) => out.push(m),
      () => runtime({ webgpu: false }),
    );
    await handle({ type: "init", model: new ArrayBuffer(1), identity, rect: true });
    await handle(infer(7));
    await handle({ type: "dispose" });
    expect(out.map((m) => m.type)).toEqual(["event", "ready", "result", "disposed"]);
    expect(out[1]).toEqual({ type: "ready", mode: "cpu", fallbackReason: "sem WebGPU", gpu: null });
    expect(out[2]).toMatchObject({ type: "result", id: 7, result: { mode: "cpu" } });
  });

  it("infer antes de init, init repetido e falhas viram mensagens de erro", async () => {
    const out: WorkerResponse[] = [];
    const handle = createWorkerHandler(
      (m) => out.push(m),
      () => runtime({ failRun: true }),
    );
    await handle(infer(1));
    await handle({ type: "init", model: new ArrayBuffer(1), identity, prefer: "cpu" });
    await handle({ type: "init", model: new ArrayBuffer(1), identity });
    await handle(infer(2));
    expect(out).toEqual([
      { type: "error", id: 1, message: "motor não iniciado" },
      { type: "ready", mode: "cpu", fallbackReason: null, gpu: null },
      { type: "error", id: null, message: "motor já iniciado" },
      { type: "error", id: 2, message: "falha na inferência (cpu): falhou" },
    ]);
  });

  it("init que falha informa o motivo", async () => {
    const out: WorkerResponse[] = [];
    const handle = createWorkerHandler(
      (m) => out.push(m),
      () => runtime({ webgpu: false, failCpu: true }),
    );
    await handle({ type: "init", model: new ArrayBuffer(1), identity });
    expect(out.at(-1)).toEqual({ type: "error", id: null, message: "falha ao abrir o modelo na CPU: wasm ausente" });
  });
});

/** Worker falso que entrega as mensagens ao handler, como o navegador faria. */
function fakeWorker(rt: Runtime): WorkerLike & { transfers: unknown[][]; terminated: boolean } {
  const worker = {
    onmessage: null as WorkerLike["onmessage"],
    transfers: [] as unknown[][],
    terminated: false,
    postMessage(msg: WorkerRequest, transfer: Transferable[] = []) {
      worker.transfers.push(transfer);
      void handle(msg);
    },
    terminate() {
      worker.terminated = true;
    },
  };
  const handle = createWorkerHandler(
    (m) => worker.onmessage?.({ data: m }),
    () => rt,
  );
  return worker;
}

describe("cliente do worker", () => {
  it("start, infer, eventos e close", async () => {
    const events: unknown[] = [];
    const worker = fakeWorker(runtime({ webgpu: false }));
    const client = new PoseWorkerClient(worker, (e) => events.push(e));
    const model = new ArrayBuffer(1);
    expect(await client.start({ model, identity })).toEqual({ mode: "cpu", fallbackReason: "sem WebGPU", gpu: null });
    expect(events).toEqual([{ type: "fallback", from: "webgpu", to: "cpu", reason: "sem WebGPU" }]);
    const pixels = new ArrayBuffer(4 * 4 * 4);
    const result = await client.infer({ pixels, width: 4, height: 4, sourceId: "s", frameIndex: 0, timestampMs: 0 });
    expect(result.frame.persons).toEqual([]);
    expect(worker.transfers.slice(0, 2)).toEqual([[model], [pixels]]);
    await client.close();
    expect(worker.terminated).toBe(true);
  });

  it("erros do worker rejeitam a promessa certa", async () => {
    const client = new PoseWorkerClient(fakeWorker(runtime({ webgpu: false, failCpu: true })));
    await expect(client.start({ model: new ArrayBuffer(1), identity })).rejects.toThrow(/wasm ausente/);
    await expect(
      client.infer({ pixels: new ArrayBuffer(64), width: 4, height: 4, sourceId: "s", frameIndex: 0, timestampMs: 0 }),
    ).rejects.toThrow("motor não iniciado");
  });

  it("start duplicado é recusado e close rejeita pendentes", async () => {
    const posted: WorkerRequest[] = [];
    const worker: WorkerLike = {
      onmessage: null,
      postMessage: (m) => posted.push(m),
      terminate: () => undefined,
    };
    const client = new PoseWorkerClient(worker);
    const deliver = (m: WorkerResponse): void => {
      worker.onmessage?.({ data: m });
    };
    const first = client.start({ model: new ArrayBuffer(1), identity });
    await expect(client.start({ model: new ArrayBuffer(1), identity })).rejects.toThrow(/em andamento/);
    deliver({ type: "ready", mode: "webgpu", fallbackReason: null, gpu: null });
    await first;
    const pending = client.infer({
      pixels: new ArrayBuffer(64),
      width: 4,
      height: 4,
      sourceId: "s",
      frameIndex: 0,
      timestampMs: 0,
    });
    const closing = client.close();
    deliver({ type: "disposed" });
    await closing;
    await expect(pending).rejects.toThrow("motor encerrado");
    expect(posted.map((m) => m.type)).toEqual(["init", "infer", "dispose"]);
  });
});

describe("diagnóstico pelo worker", () => {
  const withDestroy = (rt: Runtime, ok: boolean): Runtime => ({
    ...rt,
    destroyDevice: () => (ok ? Promise.resolve() : Promise.reject(new Error("sem dispositivo"))),
  });

  it("simula a perda e informa o resultado", async () => {
    const client = new PoseWorkerClient(fakeWorker(withDestroy(runtime(), true)));
    await expect(client.simulateDeviceLoss()).rejects.toThrow("motor não iniciado");
    await client.start({ model: new ArrayBuffer(1), identity });
    await expect(client.simulateDeviceLoss()).resolves.toBe("dispositivo WebGPU destruído");
  });

  it("erro do runtime volta como recusa", async () => {
    const client = new PoseWorkerClient(fakeWorker(withDestroy(runtime(), false)));
    await client.start({ model: new ArrayBuffer(1), identity });
    await expect(client.simulateDeviceLoss()).rejects.toThrow("sem dispositivo");
  });

  it("um diagnóstico por vez", async () => {
    const worker: WorkerLike = { onmessage: null, postMessage: () => undefined, terminate: () => undefined };
    const client = new PoseWorkerClient(worker);
    void client.simulateDeviceLoss();
    await expect(client.simulateDeviceLoss()).rejects.toThrow(/em andamento/);
  });
});

describe("fechar um worker preso", () => {
  it("encerra à força depois do limite e rejeita os pedidos pendentes (#268)", async () => {
    let encerrado = false;
    const mudo: WorkerLike = {
      onmessage: null,
      postMessage: () => undefined,
      terminate: () => {
        encerrado = true;
      },
    };
    const client = new PoseWorkerClient(mudo);
    const { pixels, width, height, sourceId, frameIndex, timestampMs } = infer(1) as Extract<
      WorkerRequest,
      { type: "infer" }
    >;
    const pendente = client.infer({ pixels, width, height, sourceId, frameIndex, timestampMs });
    const recusado = expect(pendente).rejects.toThrow("motor encerrado");
    await client.close(10);
    await recusado;
    expect(encerrado).toBe(true);
  });
});
