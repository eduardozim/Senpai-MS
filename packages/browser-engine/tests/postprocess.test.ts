import { describe, expect, it } from "vitest";

import { CHANNELS } from "../src/constants";
import { decode } from "../src/decode";
import { letterboxParams } from "../src/letterbox";
import { argsortDesc, iou, nms } from "../src/nms";
import { toPoseFrame, type PoseModel } from "../src/poseFrame";
import { reference } from "./helpers";

describe("NMS igual ao de onnx_pose.py", () => {
  it.each(reference.nms.map((c) => [c.seed, c.iou, c] as const))("semente %i, IoU %f", (_, thr, c) => {
    expect(nms(Float32Array.from(c.boxes), Float32Array.from(c.scores), thr)).toEqual(c.keep);
  });

  it("vazio e caixa única", () => {
    expect(nms(new Float32Array(0), new Float32Array(0))).toEqual([]);
    expect(nms(Float32Array.from([0, 0, 1, 1]), Float32Array.from([0.9]))).toEqual([0]);
  });

  it("empate mantém a ordem original", () => {
    expect(argsortDesc(Float32Array.from([0.5, 0.9, 0.5, 0.9]))).toEqual([1, 3, 0, 2]);
  });

  it("IoU no limite não suprime (só acima)", () => {
    // Duas caixas 2x1 que se sobrepõem em 1x1: IoU = 1 / 3.
    const boxes = Float32Array.from([0, 0, 2, 1, 1, 0, 3, 1]);
    expect(iou(boxes, 0, 1)).toBeCloseTo(1 / 3, 6);
    expect(nms(boxes, Float32Array.from([0.9, 0.8]), Math.fround(1 / 3))).toEqual([0, 1]);
    expect(nms(boxes, Float32Array.from([0.9, 0.8]), 0.3)).toEqual([0]);
  });

  it("caixa degenerada tem IoU 0", () => {
    expect(iou(Float32Array.from([0, 0, 0, 0, 0, 0, 0, 0]), 0, 1)).toBe(0);
  });

  it("rejeita tamanhos incoerentes", () => {
    expect(() => nms(new Float32Array(3), new Float32Array(1))).toThrow(RangeError);
  });
});

describe("decode igual ao de onnx_pose.py", () => {
  it.each(reference.decode.map((c) => [c.seed, c.orig, c.rect, c] as const))(
    "semente %i, imagem %j, rect=%s",
    (_, [h, w], rect, c) => {
      const geo = letterboxParams(h, w, 640, rect);
      const dets = decode(
        Float32Array.from(c.output),
        [1, CHANNELS, c.anchors],
        geo,
        c.max_nms === null ? {} : { maxNms: c.max_nms },
      );
      expect(dets.map((d) => ({ box: [...d.box], score: d.score, keypoints: Array.from(d.keypoints) }))).toEqual(
        c.detections,
      );
    },
  );

  it("nenhum candidato acima da confiança", () => {
    const geo = letterboxParams(640, 640);
    expect(decode(new Float32Array(CHANNELS * 3), [1, CHANNELS, 3], geo)).toEqual([]);
  });

  it("maxDet corta o resultado", () => {
    const c = reference.decode[0];
    const geo = letterboxParams(c.orig[0], c.orig[1], 640, c.rect);
    const dets = decode(Float32Array.from(c.output), [1, CHANNELS, c.anchors], geo, { maxDet: 2 });
    expect(dets).toHaveLength(2);
    expect(dets[0].score).toBe(c.detections[0].score);
  });

  it("rejeita formas inesperadas", () => {
    const geo = letterboxParams(640, 640);
    expect(() => decode(new Float32Array(57), [1, 57, 1], geo)).toThrow(/esperada saída/);
    expect(() => decode(new Float32Array(56), [56, 1], geo)).toThrow(/esperada saída/);
    expect(() => decode(new Float32Array(55), [1, CHANNELS, 1], geo)).toThrow(/esperados/);
  });
});

describe("pose.v1", () => {
  const python = reference.pose_frame.frame as { model: PoseModel; source_id: string; frame_index: number };

  it("igual ao to_pose_frame do Python (validado contra o schema na geração)", () => {
    const c = reference.decode.find((d) => d.seed === reference.pose_frame.decode_seed);
    if (c === undefined) throw new Error("caso de decode ausente");
    const geo = letterboxParams(c.orig[0], c.orig[1], 640, c.rect);
    const dets = decode(Float32Array.from(c.output), [1, CHANNELS, c.anchors], geo);
    const frame = toPoseFrame(dets, geo, python.model, python.source_id, python.frame_index, 233.5);
    expect(JSON.parse(JSON.stringify(frame))).toEqual(python);
  });

  it.each([
    ["", 0, 0, /source_id/],
    ["s", -1, 0, /frame_index/],
    ["s", 1.5, 0, /frame_index/],
    ["s", 0, -1, /timestamp_ms/],
    ["s", 0, Number.POSITIVE_INFINITY, /timestamp_ms/],
  ] as const)("rejeita source_id=%j frame_index=%f timestamp=%f", (sourceId, frameIndex, ts, error) => {
    expect(() => toPoseFrame([], letterboxParams(10, 10), python.model, sourceId, frameIndex, ts)).toThrow(error);
  });

  it("rejeita modelo sem nome ou com SHA-256 inválido", () => {
    const geo = letterboxParams(10, 10);
    expect(() => toPoseFrame([], geo, { ...python.model, name: "" }, "s", 0, 0)).toThrow(/nome/);
    expect(() => toPoseFrame([], geo, { ...python.model, weights_sha256: "abc" }, "s", 0, 0)).toThrow(/sha256/);
  });
});
