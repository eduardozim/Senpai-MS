import { describe, expect, it, vi } from "vitest";

import { CHANNELS } from "../src/constants";
import {
  EngineError,
  type EngineEvent,
  type FrameInput,
  type Mode,
  PoseEngine,
  type PoseSession,
  type Runtime,
} from "../src/engine";

const SHA = "a".repeat(64);
const identity = { name: "yolo26n-pose", weightsSha256: SHA, params: { source_sha256: "b".repeat(64) } };

/** Saída com uma pessoa no centro da entrada. */
function fakeOutput(height: number, width: number): { data: Float32Array; dims: number[] } {
  const anchors = 2;
  const data = new Float32Array(CHANNELS * anchors);
  const set = (ch: number, v: number): void => {
    data[ch * anchors] = v;
  };
  set(0, width / 2);
  set(1, height / 2);
  set(2, 40);
  set(3, 80);
  set(4, 0.9);
  for (let k = 0; k < 17; k++) {
    set(5 + k * 3, width / 2);
    set(6 + k * 3, height / 2);
    set(7 + k * 3, 0.8);
  }
  return { data, dims: [1, CHANNELS, anchors] };
}

interface FakeOptions {
  webgpuReason?: string | null;
  failOpen?: Partial<Record<Mode, Error>>;
  failRun?: Error;
  failRelease?: boolean;
  watchError?: Error;
}

function fakeRuntime(opts: FakeOptions = {}) {
  let loseDevice: (reason: string) => void = () => undefined;
  const opened: Mode[] = [];
  const released: Mode[] = [];
  const runs: Mode[] = [];
  const runtime: Runtime = {
    webgpuUnavailableReason: () => Promise.resolve(opts.webgpuReason ?? null),
    createSession(_model: Uint8Array, mode: Mode): Promise<PoseSession> {
      const err = opts.failOpen?.[mode];
      if (err) return Promise.reject(err);
      opened.push(mode);
      return Promise.resolve({
        run(_input: Float32Array, height: number, width: number) {
          runs.push(mode);
          return opts.failRun ? Promise.reject(opts.failRun) : Promise.resolve(fakeOutput(height, width));
        },
        release() {
          released.push(mode);
          return opts.failRelease ? Promise.reject(new Error("não liberou")) : Promise.resolve();
        },
      });
    },
    watchDeviceLoss() {
      if (opts.watchError) return Promise.reject(opts.watchError);
      return new Promise<string>((resolve) => {
        loseDevice = resolve;
      });
    },
  };
  return {
    runtime,
    opened,
    released,
    runs,
    lose: (reason: string) => {
      loseDevice(reason);
    },
  };
}

function frame(index = 0): FrameInput {
  return {
    pixels: new Uint8ClampedArray(48 * 64 * 4),
    width: 64,
    height: 48,
    sourceId: "camera-1",
    frameIndex: index,
    timestampMs: index * 33.3,
  };
}

async function create(fake: ReturnType<typeof fakeRuntime>, prefer?: Mode) {
  const events: EngineEvent[] = [];
  const engine = await PoseEngine.create({
    model: new Uint8Array(4),
    identity,
    runtime: fake.runtime,
    ...(prefer ? { prefer } : {}),
    onEvent: (e) => events.push(e),
  });
  return { engine, events };
}

const flush = () => new Promise((resolve) => setTimeout(resolve, 0));

describe("escolha do modo", () => {
  it("usa o WebGPU quando disponível, sem fallback", async () => {
    const fake = fakeRuntime();
    const { engine, events } = await create(fake);
    expect(engine.mode).toBe("webgpu");
    expect(engine.fallbackReason).toBeNull();
    expect(engine.state).toBe("ready");
    expect(events).toEqual([]);
    const result = await engine.infer(frame());
    expect(result.mode).toBe("webgpu");
    expect(result.frame.model).toMatchObject({ runtime: "webgpu", precision: "fp32", weights_sha256: SHA });
    expect(result.frame.model.params).toMatchObject({ conf: 0.25, iou: 0.5, imgsz: 640, rect: true, format: "onnx" });
    expect(result.frame.persons).toHaveLength(1);
    expect(result.frame.persons[0].keypoints[0].x).toBeCloseTo(0.5, 5);
    expect(result.timings.inferenceMs).toBeGreaterThanOrEqual(0);
  });

  it("sem WebGPU no navegador: CPU, com o motivo", async () => {
    const fake = fakeRuntime({ webgpuReason: "navigator.gpu ausente" });
    const { engine, events } = await create(fake);
    expect(engine.mode).toBe("cpu");
    expect(engine.fallbackReason).toBe("navigator.gpu ausente");
    expect(events).toEqual([{ type: "fallback", from: "webgpu", to: "cpu", reason: "navigator.gpu ausente" }]);
    expect((await engine.infer(frame())).frame.model.runtime).toBe("cpu");
  });

  it("modelo não abre no WebGPU: CPU, com o erro do ONNX Runtime", async () => {
    const fake = fakeRuntime({ failOpen: { webgpu: new Error("operador sem suporte") } });
    const { engine } = await create(fake);
    expect(engine.mode).toBe("cpu");
    expect(engine.fallbackReason).toBe("falha ao abrir o modelo no WebGPU: operador sem suporte");
  });

  it("CPU pedida explicitamente não é fallback", async () => {
    const fake = fakeRuntime();
    const { engine, events } = await create(fake, "cpu");
    expect(engine.mode).toBe("cpu");
    expect(engine.fallbackReason).toBeNull();
    expect(events).toEqual([]);
    expect(fake.opened).toEqual(["cpu"]);
  });

  it("CPU também falha: erro explícito, sem nova tentativa", async () => {
    const fake = fakeRuntime({ webgpuReason: "sem adaptador", failOpen: { cpu: new Error("wasm ausente") } });
    const events: EngineEvent[] = [];
    await expect(
      PoseEngine.create({ model: new Uint8Array(1), identity, runtime: fake.runtime, onEvent: (e) => events.push(e) }),
    ).rejects.toThrow(EngineError);
    expect(events.map((e) => e.type)).toEqual(["fallback", "failed"]);
    expect(events[1]).toMatchObject({ reason: "falha ao abrir o modelo na CPU: wasm ausente" });
  });
});

describe("perda do dispositivo WebGPU", () => {
  it("avisa, passa para a CPU e marca os quadros seguintes", async () => {
    const fake = fakeRuntime();
    const { engine, events } = await create(fake);
    expect((await engine.infer(frame(0))).mode).toBe("webgpu");
    fake.lose("destroyed: GPU reset");
    await flush();
    const after = await engine.infer(frame(1));
    expect(after.mode).toBe("cpu");
    expect(after.frame.model.runtime).toBe("cpu");
    expect(engine.mode).toBe("cpu");
    expect(engine.fallbackReason).toBe("dispositivo WebGPU perdido: destroyed: GPU reset");
    expect(events).toEqual([
      { type: "device-lost", reason: "destroyed: GPU reset" },
      { type: "fallback", from: "webgpu", to: "cpu", reason: "dispositivo WebGPU perdido: destroyed: GPU reset" },
    ]);
    expect(fake.released).toEqual(["webgpu"]);
    expect(fake.runs).toEqual(["webgpu", "cpu"]);
  });

  it("falha ao liberar a sessão perdida não impede a CPU", async () => {
    const fake = fakeRuntime({ failRelease: true });
    const { engine } = await create(fake);
    fake.lose("unknown");
    await flush();
    expect((await engine.infer(frame())).mode).toBe("cpu");
  });

  it("perda seguida de falha na CPU deixa o motor em failed", async () => {
    const fake = fakeRuntime({ failOpen: { cpu: new Error("sem memória") } });
    const { engine, events } = await create(fake);
    fake.lose("destroyed");
    await flush();
    await expect(engine.infer(frame())).rejects.toThrow("falha ao abrir o modelo na CPU: sem memória");
    expect(engine.state).toBe("failed");
    expect(events.at(-1)).toMatchObject({ type: "failed" });
  });

  it("monitoramento indisponível vira aviso", async () => {
    const fake = fakeRuntime({ watchError: new Error("device não exposto") });
    const { engine, events } = await create(fake);
    await flush();
    expect(engine.mode).toBe("webgpu");
    expect(events).toEqual([
      { type: "warning", reason: "perda do dispositivo WebGPU não monitorada: device não exposto" },
    ]);
  });

  it("perda depois de encerrar é ignorada", async () => {
    const fake = fakeRuntime();
    const { engine, events } = await create(fake);
    await engine.dispose();
    fake.lose("destroyed");
    await flush();
    expect(events).toEqual([]);
    expect(engine.state).toBe("disposed");
  });
});

describe("inferência", () => {
  it("erro do ONNX Runtime chega como EngineError com o modo", async () => {
    const fake = fakeRuntime({ failRun: new Error("out of memory") });
    const { engine } = await create(fake);
    await expect(engine.infer(frame())).rejects.toThrow("falha na inferência (webgpu): out of memory");
    expect(engine.state).toBe("ready");
  });

  it("quadros simultâneos passam um por vez, na ordem", async () => {
    const fake = fakeRuntime();
    const { engine } = await create(fake);
    const results = await Promise.all([0, 1, 2].map((i) => engine.infer(frame(i))));
    expect(results.map((r) => r.frame.frame_index)).toEqual([0, 1, 2]);
  });

  it("metadados inválidos são rejeitados antes de rodar o modelo", async () => {
    const fake = fakeRuntime();
    const { engine } = await create(fake);
    await expect(engine.infer({ ...frame(), sourceId: "" })).rejects.toThrow(/source_id/);
    expect(fake.runs).toEqual([]);
    expect((await engine.infer(frame())).mode).toBe("webgpu"); // a fila segue depois do erro
  });

  it("encerrado: libera a sessão uma vez e recusa quadros", async () => {
    const fake = fakeRuntime();
    const { engine } = await create(fake);
    await engine.dispose();
    await engine.dispose();
    expect(fake.released).toEqual(["webgpu"]);
    await expect(engine.infer(frame())).rejects.toThrow("motor encerrado");
  });

  it("usa a entrada quadrada com rect=false", async () => {
    const fake = fakeRuntime();
    const run = vi.fn((_i: Float32Array, h: number, w: number) => Promise.resolve(fakeOutput(h, w)));
    const runtime: Runtime = {
      ...fake.runtime,
      createSession: () => Promise.resolve({ run, release: () => Promise.resolve() }),
    };
    const engine = await PoseEngine.create({ model: new Uint8Array(1), identity, runtime, rect: false });
    const result = await engine.infer(frame());
    expect(run).toHaveBeenCalledWith(expect.any(Float32Array), 640, 640);
    expect(result.frame.model.params.rect).toBe(false);
  });
});
