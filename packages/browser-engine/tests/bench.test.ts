import { describe, expect, it } from "vitest";

import {
  aggregateReps,
  buildBenchReport,
  type BenchOptions,
  isNotableLog,
  MAX_SOURCES,
  mean,
  parseReference,
  placements,
  planSteps,
  reducedSize,
  stdev,
  type Step,
  stepDurationMs,
  stepLabel,
  stringify,
  summarizeLoss,
  summarizeWindow,
  TIMING,
  totalDurationMs,
} from "../poc/benchProtocol";
import type { Sample } from "../poc/stats";

const ALL: BenchOptions = {
  modes: ["webgpu", "cpu"],
  equivalence: true,
  operators: true,
  concurrency: true,
  reducedCapture: true,
  deviceLoss: true,
};

const sample = (at: number, mode: Sample["mode"] = "webgpu", wallMs = 50): Sample => ({
  mode,
  at,
  captureMs: 5,
  wallMs,
  preprocessMs: 10,
  inferenceMs: wallMs - 11,
  postprocessMs: 1,
  poseBytes: 2000,
  persons: 1,
});

describe("roteiro", () => {
  it("todos os passos, na ordem", () => {
    const steps = planSteps(ALL);
    expect(steps[0]).toEqual({ kind: "operators" });
    const kinds = steps.map((s) => s.kind);
    // operadores; por modo: equivalência, 2 desempenhos, 4 + 3 de concorrência; 3 perdas
    expect(kinds.length).toBe(1 + 2 * (1 + 2 + MAX_SOURCES + MAX_SOURCES - 1) + 3);
    expect(
      steps
        .filter((s) => s.kind === "concurrency" && s.arch === "shared")
        .map((s) => s.kind === "concurrency" && s.sources),
    ).toEqual([2, 3, 4, 2, 3, 4]);
    expect(steps.slice(-3)).toEqual([
      { kind: "device-loss", arch: "workers", sources: 1 },
      { kind: "device-loss", arch: "shared", sources: 4 },
      { kind: "device-loss", arch: "workers", sources: 4 },
    ]);
  });

  it("sem WebGPU não há operadores nem perda do dispositivo", () => {
    const steps = planSteps({ ...ALL, modes: ["cpu"] });
    expect(steps.some((s) => s.kind === "operators" || s.kind === "device-loss")).toBe(false);
  });

  it("só o desempenho com a captura inteira quando o resto está desligado", () => {
    expect(
      planSteps({
        modes: ["webgpu"],
        equivalence: false,
        operators: false,
        concurrency: false,
        reducedCapture: false,
        deviceLoss: false,
      }),
    ).toEqual([{ kind: "performance", mode: "webgpu", capture: "full" }]);
    expect(planSteps({ ...ALL, modes: [] }).length).toBe(0);
  });

  it("duração e rótulos de cada tipo de passo", () => {
    const steps: Step[] = [
      { kind: "equivalence", mode: "cpu" },
      { kind: "operators" },
      { kind: "performance", mode: "webgpu", capture: "full" },
      { kind: "performance", mode: "webgpu", capture: "reduced" },
      { kind: "concurrency", mode: "cpu", arch: "shared", sources: 3 },
      { kind: "device-loss", arch: "workers", sources: 4 },
    ];
    expect(steps.map(stepLabel)).toEqual([
      "equivalência (cpu)",
      "operadores no WebGPU (P7)",
      "desempenho (webgpu, captura inteira)",
      "desempenho (webgpu, captura reduzida)",
      "3 fonte(s) (cpu, worker compartilhado)",
      "perda do dispositivo com 4 fonte(s) (um worker por fonte)",
    ]);
    expect(stepDurationMs(steps[2])).toBe(TIMING.openMs + TIMING.warmupMs + TIMING.reps * TIMING.repMs);
    expect(stepDurationMs(steps[4])).toBe(3 * TIMING.openMs + TIMING.warmupMs + TIMING.concurrencyMs);
    expect(stepDurationMs(steps[5])).toBe(4 * TIMING.openMs + TIMING.lossBeforeMs + TIMING.lossAfterMs);
    expect(totalDurationMs(steps)).toBe(steps.reduce((a, s) => a + stepDurationMs(s), 0));
    expect(totalDurationMs([])).toBe(0);
    // previsão do roteiro completo: um navegador em cerca de 15 a 20 minutos
    expect(totalDurationMs(planSteps(ALL)) / 60_000).toBeLessThan(25);
  });
});

describe("captura reduzida", () => {
  it("lado maior em 640, mantendo a proporção", () => {
    expect(reducedSize(1920, 1080)).toEqual({ width: 640, height: 360 });
    expect(reducedSize(3840, 2160)).toEqual({ width: 640, height: 360 });
    expect(reducedSize(1080, 1920)).toEqual({ width: 360, height: 640 });
    expect(reducedSize(10_000, 1)).toEqual({ width: 640, height: 1 });
  });

  it("não amplia quadro pequeno e rejeita tamanho inválido", () => {
    expect(reducedSize(320, 240)).toEqual({ width: 320, height: 240 });
    expect(() => reducedSize(0, 10)).toThrow(RangeError);
  });
});

describe("medidas", () => {
  it("janela conta só as amostras dentro dela", () => {
    const samples = [sample(500), sample(1000), sample(1500, "cpu", 90), sample(2000), sample(3500)];
    const w = summarizeWindow({ samples, startMs: 1000, endMs: 3000, dropped: 4, errors: 1 });
    expect(w.frames).toBe(3);
    expect(w.fps).toBeCloseTo(1.5, 9);
    expect(w.modes).toEqual({ webgpu: 2, cpu: 1 });
    expect(w.wall).toEqual({ p50: 50, p95: 90 });
    expect(w.capture).toEqual({ p50: 5, p95: 5 });
    expect(w).toMatchObject({ dropped: 4, errors: 1 });
    expect(summarizeWindow({ samples: [], startMs: 5, endMs: 5, dropped: 0, errors: 0 })).toMatchObject({
      frames: 0,
      fps: 0,
    });
    expect(() => summarizeWindow({ samples, startMs: 2, endMs: 1, dropped: 0, errors: 0 })).toThrow(RangeError);
  });

  it("média e desvio padrão", () => {
    expect(mean([])).toBeNull();
    expect(mean([2, 4])).toBe(3);
    expect(stdev([1])).toBeNull();
    expect(stdev([2, 4, 4, 4, 5, 5, 7, 9])).toBeCloseTo(2.138, 3);
  });

  it("repetições: fps de cada uma e percentis sobre todas", () => {
    const samples = [sample(100), sample(200), sample(1100), sample(1200), sample(1300)];
    const out = aggregateReps([
      { samples, startMs: 0, endMs: 1000, dropped: 1, errors: 0 },
      { samples, startMs: 1000, endMs: 2000, dropped: 2, errors: 1 },
    ]);
    expect(out.fps_per_rep).toEqual([2, 3]);
    expect(out.fps_mean).toBe(2.5);
    expect(out.fps_stdev).toBeCloseTo(Math.SQRT1_2, 9);
    expect(out.pooled).toMatchObject({ frames: 5, fps: 2.5, dropped: 3, errors: 1 });
    expect(aggregateReps([])).toMatchObject({
      fps_per_rep: [],
      fps_mean: null,
      fps_stdev: null,
      pooled: { frames: 0, fps: 0 },
    });
  });

  it("perda do dispositivo: antes, depois e o primeiro quadro na CPU", () => {
    const samples = [sample(100), sample(900), sample(1100, "webgpu"), sample(1400, "cpu"), sample(1600, "cpu")];
    expect(summarizeLoss(samples, 1000, [500, 1050])).toEqual({
      frames_before: 2,
      frames_after: 3,
      modes_after: { webgpu: 1, cpu: 2 },
      first_cpu_after_ms: 400,
      errors_after: 1,
    });
    expect(summarizeLoss([sample(1)], 0, [])).toMatchObject({ first_cpu_after_ms: null, frames_after: 1 });
  });
});

describe("logs do ONNX Runtime", () => {
  it("texto dos argumentos do console", () => {
    const cyclic: { self?: unknown } = {};
    cyclic.self = cyclic;
    expect(stringify("a")).toBe("a");
    expect(stringify(new TypeError("x"))).toBe("TypeError: x");
    expect(stringify(3)).toBe("3");
    expect(stringify(true)).toBe("true");
    expect(stringify(5n)).toBe("5");
    expect(stringify(null)).toBe("null");
    expect(stringify(undefined)).toBe("undefined");
    expect(stringify({ a: 1 })).toBe('{"a":1}');
    expect(stringify(Symbol("s"))).toBe("symbol");
    expect(stringify(cyclic)).toBe("[object]");
  });

  it("lê onde cada parte do grafo ficou (P7)", () => {
    const lines = [
      "2026-12-11 [V:onnxruntime:, session_state_utils.cc:1] Node(s) placed on [WebGpuExecutionProvider]. Number of nodes: 310",
      "Node(s) placed on [CPUExecutionProvider]. Number of nodes: 4",
      "All nodes placed on [JsExecutionProvider]",
      "outra linha",
    ];
    expect(placements(lines)).toEqual([
      { provider: "WebGpuExecutionProvider", nodes: 310 },
      { provider: "CPUExecutionProvider", nodes: 4 },
      { provider: "JsExecutionProvider", nodes: null },
    ]);
    expect(lines.map(isNotableLog)).toEqual([true, true, true, false]);
    expect(isNotableLog("[W:onnxruntime:, x] Some nodes were not assigned to the preferred execution providers")).toBe(
      true,
    );
  });
});

describe("referência local", () => {
  const valid = {
    onnx_sha256: "a".repeat(64),
    frames: [{ label: "bus.jpg@1080x810", file: "frame0.rgba", width: 810, height: 1080, expected: {} }],
  };

  it("aceita o arquivo do make_ts_fixtures", () => {
    expect(parseReference(valid)).toEqual({
      onnxSha256: "a".repeat(64),
      frames: [{ label: "bus.jpg@1080x810", file: "frame0.rgba", width: 810, height: 1080 }],
    });
  });

  it("rejeita arquivo malformado", () => {
    expect(() => parseReference(null)).toThrow(/onnx_sha256/);
    expect(() => parseReference({ frames: [] })).toThrow(/onnx_sha256/);
    expect(() => parseReference({ ...valid, frames: [] })).toThrow(/sem quadros/);
    for (const bad of [
      null,
      { ...valid.frames[0], width: 0 },
      { ...valid.frames[0], height: 1.5 },
      { ...valid.frames[0], file: 1 },
    ]) {
      expect(() => parseReference({ ...valid, frames: [bad] })).toThrow(/quadro 0/);
    }
  });
});

describe("relatório do benchmark", () => {
  it("esquema e data", () => {
    const r = buildBenchReport({ results: [] }, new Date("2026-12-11T12:00:00Z"));
    expect(r).toEqual({ schema: "senpai.bench-report.v1", generated_at: "2026-12-11T12:00:00.000Z", results: [] });
  });
});
