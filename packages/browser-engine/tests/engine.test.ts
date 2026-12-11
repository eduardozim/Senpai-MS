import { describe, expect, it, vi } from "vitest";

import { CHANNELS } from "../src/constants";
import {
  EngineError,
  type EngineEvent,
  type FrameInput,
  type GpuInfo,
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
  /** Inferência no WebGPU que nunca termina, como num dispositivo destruído no meio dela. */
  hangWebgpuRun?: boolean;
  hangRelease?: boolean;
  watchError?: Error;
  gpu?: GpuInfo | null | Error;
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
          if (opts.hangWebgpuRun && mode === "webgpu") return new Promise(() => undefined);
          return opts.failRun ? Promise.reject(opts.failRun) : Promise.resolve(fakeOutput(height, width));
        },
        release() {
          released.push(mode);
          if (opts.hangRelease) return new Promise(() => undefined);
          return opts.failRelease ? Promise.reject(new Error("não liberou")) : Promise.resolve();
        },
      });
    },
    ...(opts.gpu === undefined
      ? {}
      : {
          gpuInfo: () => (opts.gpu instanceof Error ? Promise.reject(opts.gpu) : Promise.resolve(opts.gpu ?? null)),
        }),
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

describe("simulação de perda (diagnóstico da POC)", () => {
  it("destrói o dispositivo e o motor reage como numa perda real", async () => {
    const fake = fakeRuntime();
    const runtime: Runtime = {
      ...fake.runtime,
      destroyDevice: () => {
        fake.lose("destroyed: simulado");
        return Promise.resolve();
      },
    };
    const events: EngineEvent[] = [];
    const engine = await PoseEngine.create({
      model: new Uint8Array(1),
      identity,
      runtime,
      onEvent: (e) => events.push(e),
    });
    await engine.simulateDeviceLoss();
    await flush();
    expect((await engine.infer(frame())).mode).toBe("cpu");
    expect(events.map((e) => e.type)).toEqual(["device-lost", "fallback"]);
    await expect(engine.simulateDeviceLoss()).rejects.toThrow(/só é possível simular a perda no modo WebGPU/);
  });

  it("recusa sem suporte no runtime, em CPU ou com o motor encerrado", async () => {
    const fake = fakeRuntime();
    const { engine } = await create(fake);
    await expect(engine.simulateDeviceLoss()).rejects.toThrow(/não oferece a simulação/);
    const { engine: cpu } = await create(fakeRuntime(), "cpu");
    await expect(cpu.simulateDeviceLoss()).rejects.toThrow(/modo WebGPU/);
    await engine.dispose();
    await expect(engine.simulateDeviceLoss()).rejects.toThrow("motor indisponível");
  });
});

const GPU: GpuInfo = {
  preference: "high-performance",
  vendor: "nvidia",
  architecture: "ada",
  device: "",
  description: "",
};

describe("GPU usada", () => {
  it("registra a GPU no motor e no pose.v1 enquanto está no WebGPU", async () => {
    const fake = fakeRuntime({ gpu: GPU });
    const { engine } = await create(fake);
    expect(engine.gpu).toEqual(GPU);
    const before = await engine.infer(frame(0));
    expect(before.frame.model.params).toMatchObject({ gpu_preference: "high-performance", gpu: "nvidia/ada" });
    fake.lose("destroyed");
    await flush();
    expect(engine.gpu).toBeNull();
    const after = await engine.infer(frame(1));
    expect(after.frame.model.params).not.toHaveProperty("gpu");
    expect(after.frame.model.params).not.toHaveProperty("gpu_preference");
  });

  it("sem descrição do navegador: GPU nula, sem aviso", async () => {
    const { engine, events } = await create(fakeRuntime({ gpu: null }));
    expect(engine.gpu).toBeNull();
    expect(events).toEqual([]);
  });

  it("GPU sem nome: só a preferência no pose.v1", async () => {
    const fake = fakeRuntime({ gpu: { ...GPU, vendor: "", architecture: "" } });
    const { engine } = await create(fake);
    expect((await engine.infer(frame())).frame.model.params).toMatchObject({ gpu: "" });
  });

  it("falha ao ler a GPU vira aviso e o motor segue no WebGPU", async () => {
    const { engine, events } = await create(fakeRuntime({ gpu: new Error("sem adapterInfo") }));
    expect(engine.mode).toBe("webgpu");
    expect(engine.gpu).toBeNull();
    expect(events).toEqual([{ type: "warning", reason: "GPU usada não identificada: sem adapterInfo" }]);
  });

  it("na CPU não há GPU", async () => {
    const { engine } = await create(fakeRuntime({ gpu: GPU }), "cpu");
    expect(engine.gpu).toBeNull();
  });
});

describe("perda do dispositivo no meio da inferência", () => {
  it("encerra a inferência presa e o quadro seguinte sai na CPU", async () => {
    const fake = fakeRuntime({ hangWebgpuRun: true });
    const { engine, events } = await create(fake);
    const stuck = engine.infer(frame(0));
    const next = engine.infer(frame(1));
    await flush();
    fake.lose("destroyed: Device was destroyed.");
    await expect(stuck).rejects.toThrow(
      "falha na inferência (webgpu): dispositivo WebGPU perdido durante a inferência: destroyed: Device was destroyed.",
    );
    const result = await next;
    expect(result.mode).toBe("cpu");
    expect(result.frame.model.runtime).toBe("cpu");
    expect(events.map((e) => e.type)).toEqual(["device-lost", "fallback"]);
    expect(fake.runs).toEqual(["webgpu", "cpu"]);
  });

  it("liberação presa da sessão perdida não atrasa a CPU", async () => {
    const fake = fakeRuntime({ hangRelease: true });
    const { engine } = await create(fake);
    fake.lose("destroyed");
    await flush();
    expect((await engine.infer(frame())).mode).toBe("cpu");
    expect(fake.released).toEqual(["webgpu"]);
  });

  it("monitoramento indisponível não prende a inferência", async () => {
    const fake = fakeRuntime({ watchError: new Error("device não exposto") });
    const { engine } = await create(fake);
    expect((await engine.infer(frame())).mode).toBe("webgpu");
  });
});
