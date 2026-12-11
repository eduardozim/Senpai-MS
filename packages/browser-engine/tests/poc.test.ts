import { describe, expect, it } from "vitest";

import manifestJson from "../../../models/pose/yolo26/manifest.json";
import { checkModel, type ManifestLike, sha256Hex, toHex } from "../poc/modelCheck";
import { SourceGate } from "../poc/loop";
import { buildReport, FrameLog, type FrameRecord, poseBytes, sourceId } from "../poc/report";
import { COCO_EDGES, personDrawing } from "../poc/skeleton";
import { percentile, RollingStats, type Sample, StatsBook } from "../poc/stats";
import { COCO17_KEYPOINTS } from "../src/constants";
import type { PoseFrameV1, PosePerson } from "../src/poseFrame";

describe("estatísticas", () => {
  it("percentil pelo posto mais próximo", () => {
    expect(percentile([], 50)).toBeNull();
    expect(percentile([5], 95)).toBe(5);
    expect(percentile([4, 1, 3, 2], 50)).toBe(2);
    expect(percentile([4, 1, 3, 2], 95)).toBe(4);
    expect(percentile([1, 2, 3], 0)).toBe(1);
    expect(() => percentile([1], 101)).toThrow(RangeError);
  });

  const sample = (at: number, wallMs: number): Sample => ({
    mode: "webgpu",
    at,
    captureMs: wallMs / 10,
    wallMs,
    preprocessMs: 1,
    inferenceMs: wallMs - 2,
    postprocessMs: 1,
    poseBytes: 1000,
    persons: 1,
  });

  it("FPS, latências, janela e descartes", () => {
    const s = new RollingStats(3);
    expect(s.summary()).toMatchObject({ frames: 0, fps: null, wall: { p50: null, p95: null }, dropped: 0 });
    s.add(sample(0, 10));
    expect(s.summary().fps).toBeNull();
    s.add(sample(100, 20));
    s.add(sample(200, 30));
    s.add(sample(300, 40)); // sai a primeira
    s.drop();
    const sum = s.summary();
    expect(sum.frames).toBe(3);
    expect(sum.fps).toBeCloseTo(10, 6);
    expect(sum.wall).toEqual({ p50: 30, p95: 40 });
    expect(sum.capture).toEqual({ p50: 3, p95: 4 });
    expect(sum.inference).toEqual({ p50: 28, p95: 38 });
    expect(sum.poseBytes).toEqual({ p50: 1000, p95: 1000 });
    expect(sum.dropped).toBe(1);
    s.reset();
    expect(s.summary()).toMatchObject({ frames: 0, dropped: 0 });
  });

  it("instantes iguais não dão FPS", () => {
    const s = new RollingStats();
    s.add(sample(5, 1));
    s.add(sample(5, 1));
    expect(s.summary().fps).toBeNull();
  });

  it("rejeita janela inválida", () => {
    expect(() => new RollingStats(1)).toThrow(RangeError);
  });

  it("separa por fonte e modo: a pausa entre fontes não entra no FPS", () => {
    const book = new StatsBook();
    book.add("imagem-1", sample(0, 10));
    book.add("webcam-1", sample(60_000, 70));
    book.add("webcam-1", sample(60_100, 70));
    book.add("webcam-1", sample(60_200, 70));
    book.drop("webcam-1", "webgpu");
    book.drop("webcam-1", "cpu");
    book.add("webcam-1", { ...sample(60_300, 200), mode: "cpu" });
    expect(book.summary("webcam-1", "webgpu").fps).toBeCloseTo(10, 6);
    expect(book.summary("webcam-1", "webgpu").dropped).toBe(1);
    expect(book.summary("imagem-1", "webgpu")).toMatchObject({ frames: 1, fps: null });
    const rows = book.summaries();
    expect(rows.map((r) => [r.source_id, r.mode, r.frames, r.dropped])).toEqual([
      ["imagem-1", "webgpu", 1, 0],
      ["webcam-1", "webgpu", 3, 1],
      ["webcam-1", "cpu", 1, 1],
    ]);
    expect(book.summary("webcam-2", "cpu")).toMatchObject({ frames: 0, fps: null, dropped: 0 });
    expect(book.summaries()).toHaveLength(3); // ler não cria linha
    book.reset();
    expect(book.summaries()).toEqual([]);
  });
});

describe("portão das fontes", () => {
  it("a fonte nova invalida o laço da anterior", () => {
    const gate = new SourceGate();
    const a = gate.open();
    expect(gate.isOpen(a)).toBe(true);
    const b = gate.open();
    expect(gate.isOpen(a)).toBe(false);
    expect(gate.isOpen(b)).toBe(true);
  });

  it("parar invalida a fonte atual, e a seguinte abre", () => {
    const gate = new SourceGate();
    const a = gate.open();
    gate.close();
    expect(gate.isOpen(a)).toBe(false);
    const b = gate.open();
    expect(b).not.toBe(a);
    expect(gate.isOpen(b)).toBe(true);
  });
});

function person(confs: number[]): PosePerson {
  return {
    person_index: 0,
    score: 0.9,
    bbox: [0.1, 0.2, 0.5, 0.8],
    keypoints: COCO17_KEYPOINTS.map((name, i) => ({ name, x: i / 20, y: i / 40, conf: confs[i] ?? 0 })),
  };
}

describe("esqueleto", () => {
  it("19 ligações COCO com índices válidos", () => {
    expect(COCO_EDGES).toHaveLength(19);
    for (const [a, b] of COCO_EDGES) {
      expect(a).toBeLessThan(17);
      expect(b).toBeLessThan(17);
    }
  });

  it("desenha só pontos com confiança suficiente, em pixels", () => {
    const confs = Array<number>(17).fill(0.9);
    confs[0] = 0.1; // nariz fora
    const d = personDrawing(person(confs), 200, 400);
    expect(d.box).toEqual([20, 80, 100, 320]);
    expect(d.points).toHaveLength(16);
    expect(d.points[0]).toEqual([10, 10]); // LEFT_EYE: 1/20 * 200, 1/40 * 400
    expect(d.segments).toHaveLength(19 - 2); // as duas ligações do nariz somem
    expect(personDrawing(person(confs), 200, 400, 0).segments).toHaveLength(19);
  });
});

describe("conferência do modelo", () => {
  const manifest = manifestJson as ManifestLike;
  const expected = manifest.exports?.onnx?.sha256 ?? "";

  it("hexadecimal e SHA-256 do WebCrypto", async () => {
    expect(toHex(Uint8Array.from([0, 15, 255]).buffer)).toBe("000fff");
    expect(await sha256Hex(new TextEncoder().encode("abc").buffer)).toBe(
      "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
    );
  });

  it("aceita só o SHA-256 do manifesto", () => {
    expect(expected).toMatch(/^[0-9a-f]{64}$/);
    expect(checkModel(expected, manifest)).toMatchObject({ ok: true, expected, got: expected });
    const wrong = checkModel("0".repeat(64), manifest);
    expect(wrong.ok).toBe(false);
    expect(wrong.message).toMatch(/diferente do manifesto/);
    expect(checkModel(expected, { name: "x", sha256: "y" })).toMatchObject({ ok: false, expected: null });
  });
});

describe("relatório", () => {
  const frame: PoseFrameV1 = {
    schema_version: "pose.v1",
    source_id: "imagem-1",
    frame_index: 0,
    timestamp_ms: 0,
    image: { width: 10, height: 10 },
    model: { name: "m", weights_sha256: "a".repeat(64), runtime: "cpu", precision: "fp32", params: {} },
    persons: [person([])],
  };
  const record = (i: number): FrameRecord => ({
    source_id: "imagem-1",
    frame_index: i,
    mode: "cpu",
    capture_ms: 0.5,
    wall_ms: 1,
    timings: { preprocessMs: 0, inferenceMs: 1, postprocessMs: 0 },
    pose_bytes: poseBytes(frame),
    pose: frame,
  });

  it("bytes do pose.v1 em UTF-8", () => {
    expect(poseBytes(frame)).toBe(new TextEncoder().encode(JSON.stringify(frame)).length);
  });

  it("fontes com nome genérico", () => {
    expect(sourceId("webcam", 2)).toBe("webcam-2");
  });

  it("guarda os últimos quadros e conta os omitidos", () => {
    const log = new FrameLog(2);
    [0, 1, 2].forEach((i) => {
      log.add(record(i));
    });
    expect(log.frames.map((f) => f.frame_index)).toEqual([1, 2]);
    expect(log.framesOmitted).toBe(1);
    log.clear();
    expect(log.frames).toEqual([]);
    expect(() => new FrameLog(0)).toThrow(RangeError);
  });

  it("monta o relatório com data e esquema, sem imagens", () => {
    const report = buildReport(
      {
        environment: { userAgent: "ua", crossOriginIsolated: true, hardwareConcurrency: 8 },
        model: { name: "m", sha256: "a".repeat(64), verified: true },
        engine: {
          mode: "cpu",
          fallback_reason: "dispositivo WebGPU perdido",
          log_level: "padrão",
          gpu_preference: "default",
          gpu: null,
          last_gpu: { preference: "default", vendor: "nvidia", architecture: "lovelace", device: "", description: "" },
        },
        events: [],
        summary: [],
        frames: [record(0)],
        frames_omitted: 0,
      },
      new Date("2026-12-11T12:00:00Z"),
    );
    expect(report.schema).toBe("senpai.poc-report.v1");
    expect(report.engine.last_gpu?.vendor).toBe("nvidia");
    expect(report.generated_at).toBe("2026-12-11T12:00:00.000Z");
    expect(JSON.stringify(report)).not.toMatch(/data:image|pixels/);
  });
});
