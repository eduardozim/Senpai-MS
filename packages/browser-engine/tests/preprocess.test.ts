import { describe, expect, it } from "vitest";

import * as C from "../src/constants";
import { letterboxParams } from "../src/letterbox";
import { pyMod, roundHalfEven } from "../src/pyMath";
import { resizeBilinear } from "../src/resize";
import { NORMALIZE, preprocess } from "../src/tensor";
import { fnv1a, pattern, patternRgba, reference } from "./helpers";

describe("constantes", () => {
  it("são as mesmas de onnx_pose.py", () => {
    expect(reference.constants).toEqual({
      IMGSZ: C.IMGSZ,
      STRIDE: C.STRIDE,
      PAD_VALUE: C.PAD_VALUE,
      CONF: C.CONF,
      IOU: C.IOU,
      MAX_DET: C.MAX_DET,
      MAX_NMS: C.MAX_NMS,
      NUM_KPTS: C.NUM_KPTS,
      CHANNELS: C.CHANNELS,
    });
    expect(C.COCO17_KEYPOINTS).toHaveLength(17);
  });
});

describe("aritmética do Python", () => {
  it.each(reference.py_round)("round(%f) = %i", (x, expected) => {
    expect(roundHalfEven(x)).toBe(expected);
  });

  it("resto não negativo", () => {
    expect(pyMod(-1, 32)).toBe(31);
    expect(pyMod(33, 32)).toBe(1);
    expect(pyMod(0, 32)).toBe(0);
  });
});

describe("letterbox", () => {
  it.each(reference.letterbox.map((c) => [c.orig[0], c.orig[1], c.rect, c.geo] as const))(
    "%ix%i rect=%s igual ao Python",
    (h, w, rect, geo) => {
      expect(letterboxParams(h, w, 640, rect)).toEqual({
        origH: geo.orig_h,
        origW: geo.orig_w,
        inH: geo.in_h,
        inW: geo.in_w,
        newW: geo.new_w,
        newH: geo.new_h,
        top: geo.top,
        bottom: geo.bottom,
        left: geo.left,
        right: geo.right,
        gainX: geo.gain_x,
        gainY: geo.gain_y,
      });
    },
  );

  it("rect é o padrão", () => {
    expect(letterboxParams(720, 1280)).toMatchObject({ inH: 384, inW: 640, top: 12, bottom: 12 });
  });

  it.each([
    [0, 10],
    [10, 0],
    [-1, 5],
    [1.5, 5],
    [Number.NaN, 5],
  ])("rejeita imagem %sx%s", (h, w) => {
    expect(() => letterboxParams(h, w)).toThrow(RangeError);
  });
});

describe("redimensionamento igual ao cv2.INTER_LINEAR", () => {
  it.each(reference.resize_small.map((c) => [c.src, c.dst, c.seed, c.pixels] as const))(
    "%j para %j (pixel a pixel)",
    ([h, w, cn], [dh, dw], seed, pixels) => {
      const out = resizeBilinear(pattern(h, w, cn, seed), w, h, cn, dw, dh);
      expect(Array.from(out)).toEqual(pixels);
    },
  );

  it.each(reference.resize_large.map((c) => [c.src, c.dst, c.seed, c.fnv1a] as const))(
    "%j para %j (checksum)",
    ([h, w, cn], [dh, dw], seed, checksum) => {
      const out = resizeBilinear(pattern(h, w, cn, seed), w, h, cn, dw, dh);
      expect(out).toHaveLength(dh * dw * cn);
      expect(fnv1a(out)).toBe(checksum);
    },
  );

  it("tamanho igual devolve a mesma imagem", () => {
    const src = pattern(7, 5, 3, 1);
    expect(Array.from(resizeBilinear(src, 5, 7, 3, 5, 7))).toEqual(Array.from(src));
  });

  it("rejeita entradas inválidas", () => {
    const src = pattern(4, 4, 3, 1);
    expect(() => resizeBilinear(src, 4, 4, 0, 2, 2)).toThrow(/canais/);
    expect(() => resizeBilinear(src, 4, 4, 4, 2, 2)).toThrow(/esperados/);
    expect(() => resizeBilinear(src, 4, 4, 3, 0, 2)).toThrow(RangeError);
  });
});

describe("tensor de entrada", () => {
  it("normalização igual ao numpy (float32 / 255)", () => {
    expect(Array.from(NORMALIZE)).toEqual(reference.normalize);
  });

  it.each(reference.tensor.map((c) => [c.orig, c.rect, c.seed, c.shape, c.fnv1a] as const))(
    "%j rect=%s igual ao preprocess do Python",
    ([h, w], rect, seed, shape, checksum) => {
      const { tensor, geo } = preprocess(patternRgba(h, w, seed), w, h, rect);
      expect([1, 3, geo.inH, geo.inW]).toEqual(shape);
      expect(fnv1a(new Uint8Array(tensor.buffer))).toBe(checksum);
    },
  );

  it("borda com 114 e alfa ignorado", () => {
    const rgba = new Uint8ClampedArray(2 * 4 * 4).fill(0); // 2x4, preto, alfa 0
    const { tensor, geo } = preprocess(rgba, 4, 2);
    expect([geo.inH, geo.inW, geo.top, geo.bottom]).toEqual([320, 640, 0, 0]);
    expect(tensor[0]).toBe(0);
    const { tensor: t2, geo: g2 } = preprocess(new Uint8ClampedArray(7 * 3 * 4), 3, 7); // 7x3: 274 vai a 288
    expect([g2.newW, g2.inW, g2.left, g2.right]).toEqual([274, 288, 7, 7]);
    expect(t2[0]).toBe(NORMALIZE[114]);
  });

  it("rejeita buffer com tamanho errado", () => {
    expect(() => preprocess(new Uint8ClampedArray(10), 2, 2)).toThrow(/RGBA/);
  });
});
