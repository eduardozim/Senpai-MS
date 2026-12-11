import { beforeEach, describe, expect, it, vi } from "vitest";

// Sessão falsa do ONNX Runtime, só neste teste: confere o que o adaptador pede e devolve.
const ortMock = vi.hoisted(() => {
  const state = {
    created: [] as { model: Uint8Array; options: unknown }[],
    output: undefined as unknown,
    released: 0,
    device: undefined as unknown,
    feeds: undefined as unknown,
  };
  class Tensor {
    constructor(
      readonly type: string,
      readonly data: unknown,
      readonly dims: readonly number[],
    ) {}
  }
  const InferenceSession = {
    create: vi.fn((model: Uint8Array, options: unknown) => {
      state.created.push({ model, options });
      return Promise.resolve({
        run: (feeds: unknown) => {
          state.feeds = feeds;
          return Promise.resolve(state.output);
        },
        release: () => {
          state.released++;
          return Promise.resolve();
        },
      });
    }),
  };
  const env = {
    wasm: {} as { wasmPaths?: string; numThreads?: number },
    webgpu: {
      get device() {
        return state.device;
      },
    },
  };
  return { state, Tensor, InferenceSession, env };
});

vi.mock("onnxruntime-web", () => ({
  Tensor: ortMock.Tensor,
  InferenceSession: ortMock.InferenceSession,
  env: ortMock.env,
}));

import { createOrtRuntime } from "../src/ortRuntime";

beforeEach(() => {
  ortMock.state.created = [];
  ortMock.state.released = 0;
  ortMock.state.device = undefined;
  ortMock.state.output = undefined;
});

describe("disponibilidade do WebGPU", () => {
  it("sem navigator.gpu", async () => {
    expect(await createOrtRuntime({}, undefined).webgpuUnavailableReason()).toMatch(/navigator.gpu ausente/);
  });

  it("sem adaptador", async () => {
    const gpu = { requestAdapter: () => Promise.resolve(null) };
    expect(await createOrtRuntime({}, gpu).webgpuUnavailableReason()).toBe("nenhum adaptador WebGPU disponível");
  });

  it("requestAdapter lança", async () => {
    const gpu = { requestAdapter: () => Promise.reject(new Error("bloqueado")) };
    expect(await createOrtRuntime({}, gpu).webgpuUnavailableReason()).toBe("requestAdapter falhou: bloqueado");
  });

  it("com adaptador", async () => {
    const gpu = { requestAdapter: () => Promise.resolve({}) };
    expect(await createOrtRuntime({}, gpu).webgpuUnavailableReason()).toBeNull();
  });

  it("usa navigator.gpu por padrão", async () => {
    vi.stubGlobal("navigator", { gpu: { requestAdapter: () => Promise.resolve({}) } });
    try {
      expect(await createOrtRuntime().webgpuUnavailableReason()).toBeNull();
    } finally {
      vi.unstubAllGlobals();
    }
  });
});

describe("sessões", () => {
  it("um execution provider por modo", async () => {
    const rt = createOrtRuntime({ wasmPaths: "/ort/", numThreads: 1 });
    expect(ortMock.env.wasm).toEqual({ wasmPaths: "/ort/", numThreads: 1 });
    await rt.createSession(new Uint8Array(2), "webgpu");
    await rt.createSession(new Uint8Array(2), "cpu");
    expect(ortMock.state.created.map((c) => c.options)).toEqual([
      { executionProviders: ["webgpu"] },
      { executionProviders: ["wasm"] },
    ]);
  });

  it("entrada images [1, 3, h, w] e saída output0 em float32", async () => {
    const data = new Float32Array(56);
    ortMock.state.output = { output0: { type: "float32", data, dims: [1, 56, 1] } };
    const session = await createOrtRuntime().createSession(new Uint8Array(1), "cpu");
    const input = new Float32Array(3 * 2 * 4);
    const out = await session.run(input, 2, 4);
    expect(out).toEqual({ data, dims: [1, 56, 1] });
    expect(ortMock.state.feeds).toEqual({ images: new ortMock.Tensor("float32", input, [1, 3, 2, 4]) });
    await session.release();
    expect(ortMock.state.released).toBe(1);
  });

  it("saída ausente ou de outro tipo é erro", async () => {
    const session = await createOrtRuntime().createSession(new Uint8Array(1), "cpu");
    ortMock.state.output = {};
    await expect(session.run(new Float32Array(3), 1, 1)).rejects.toThrow("saída output0 ausente");
    ortMock.state.output = { output0: { type: "float16", data: new Uint16Array(1), dims: [1] } };
    await expect(session.run(new Float32Array(3), 1, 1)).rejects.toThrow(/tipo float16/);
  });
});

describe("perda do dispositivo", () => {
  it("resolve com o motivo do device.lost", async () => {
    ortMock.state.device = Promise.resolve({ lost: Promise.resolve({ reason: "destroyed", message: "reset" }) });
    expect(await createOrtRuntime().watchDeviceLoss()).toBe("destroyed: reset");
  });

  it("motivo sem detalhes", async () => {
    ortMock.state.device = { lost: Promise.resolve({}) };
    expect(await createOrtRuntime().watchDeviceLoss()).toBe("unknown:");
  });

  it("dispositivo não exposto é erro", async () => {
    await expect(createOrtRuntime().watchDeviceLoss()).rejects.toThrow(/não expôs/);
  });
});
