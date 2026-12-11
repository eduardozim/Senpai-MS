import referenceJson from "./fixtures/reference.json";

/** Formato de tests/fixtures/reference.json (gerado por tools/model/make_ts_fixtures.py). */
export interface GeoJson {
  orig_h: number;
  orig_w: number;
  in_h: number;
  in_w: number;
  new_w: number;
  new_h: number;
  top: number;
  bottom: number;
  left: number;
  right: number;
  gain_x: number;
  gain_y: number;
}

export interface Reference {
  opencv: string;
  constants: Record<string, number>;
  py_round: [number, number][];
  letterbox: { orig: [number, number]; rect: boolean; geo: GeoJson }[];
  resize_small: { src: [number, number, number]; seed: number; dst: [number, number]; pixels: number[] }[];
  resize_large: { src: [number, number, number]; seed: number; dst: [number, number]; fnv1a: number }[];
  normalize: number[];
  tensor: { orig: [number, number]; seed: number; rect: boolean; shape: number[]; fnv1a: number }[];
  nms: { seed: number; boxes: number[]; scores: number[]; iou: number; keep: number[] }[];
  decode: {
    seed: number;
    orig: [number, number];
    rect: boolean;
    anchors: number;
    max_nms: number | null;
    output: number[];
    detections: { box: [number, number, number, number]; score: number; keypoints: number[] }[];
  }[];
  pose_frame: { decode_seed: number; frame: unknown };
}

export const reference = referenceJson as unknown as Reference;

/** Mesma fórmula de `pattern` em make_ts_fixtures.py; canal 0 = R. */
export function pattern(h: number, w: number, cn: number, seed: number): Uint8ClampedArray {
  const out = new Uint8ClampedArray(h * w * cn);
  let i = 0;
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      for (let c = 0; c < cn; c++) {
        const v = x * 31 + y * 17 + c * 101 + ((x ^ (y * 3)) & 63) * 5 + ((x * y) % 13) * 7 + seed * 53;
        out[i++] = v & 255;
      }
    }
  }
  return out;
}

/** Imagem RGB do padrão com alfa 255, como chega do navegador. */
export function patternRgba(h: number, w: number, seed: number): Uint8ClampedArray {
  const rgb = pattern(h, w, 3, seed);
  const out = new Uint8ClampedArray(h * w * 4);
  for (let p = 0; p < h * w; p++) {
    out[p * 4] = rgb[p * 3];
    out[p * 4 + 1] = rgb[p * 3 + 1];
    out[p * 4 + 2] = rgb[p * 3 + 2];
    out[p * 4 + 3] = 255;
  }
  return out;
}

/** FNV-1a de 32 bits, o mesmo de make_ts_fixtures.py. */
export function fnv1a(bytes: Uint8Array | Uint8ClampedArray): number {
  let h = 0x811c9dc5;
  for (const b of bytes) h = Math.imul(h ^ b, 0x01000193) >>> 0;
  return h;
}
