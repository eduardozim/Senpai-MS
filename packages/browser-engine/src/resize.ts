import { checkSize } from "./letterbox";
import { f32, roundHalfEven } from "./pyMath";

/** Pixels intercalados (RGBA, RGB ou um canal), uma linha depois da outra. */
export type PixelData = Uint8Array | Uint8ClampedArray;

const COEF_SCALE = 2048; // INTER_RESIZE_COEF_SCALE do OpenCV

interface Axis {
  readonly i0: Int32Array;
  readonly i1: Int32Array;
  readonly a0: Int32Array;
  readonly a1: Int32Array;
}

function axis(src: number, dst: number, clampWeight: boolean): Axis {
  const scale = 1 / (dst / src);
  const i0 = new Int32Array(dst);
  const i1 = new Int32Array(dst);
  const a0 = new Int32Array(dst);
  const a1 = new Int32Array(dst);
  for (let d = 0; d < dst; d++) {
    let f = f32((d + 0.5) * scale - 0.5);
    let s = Math.floor(f);
    f = f32(f - s);
    if (clampWeight) {
      // Horizontal: o OpenCV prende a coordenada e zera o peso na borda.
      if (s < 0) {
        f = 0;
        s = 0;
      }
      if (s >= src - 1) {
        f = 0;
        s = src - 1;
      }
      i0[d] = s;
      i1[d] = Math.min(s + 1, src - 1);
    } else {
      // Vertical: o peso fica como está; só o índice da linha é preso à imagem.
      i0[d] = Math.min(Math.max(s, 0), src - 1);
      i1[d] = Math.min(Math.max(s + 1, 0), src - 1);
    }
    a0[d] = roundHalfEven(f32(1 - f) * COEF_SCALE);
    a1[d] = roundHalfEven(f * COEF_SCALE);
  }
  return { i0, i1, a0, a1 };
}

/**
 * Redimensionamento bilinear igual, pixel a pixel, ao `cv2.resize(..., INTER_LINEAR)` do OpenCV 4.11 em
 * x86 para imagens de 8 bits (decisão D4): pesos em ponto fixo (2048), passada horizontal em inteiros e
 * passada vertical com o arredondamento do caminho vetorizado. Conferido com o cv2 nos casos de
 * `tests/fixtures/reference.json`.
 */
export function resizeBilinear(
  src: PixelData,
  srcW: number,
  srcH: number,
  channels: number,
  dstW: number,
  dstH: number,
): Uint8ClampedArray {
  checkSize(srcH, srcW);
  checkSize(dstH, dstW);
  if (!Number.isInteger(channels) || channels < 1) throw new RangeError(`canais inválidos: ${String(channels)}`);
  if (src.length !== srcW * srcH * channels) {
    throw new RangeError(`esperados ${String(srcW * srcH * channels)} valores, recebidos ${String(src.length)}`);
  }
  const xs = axis(srcW, dstW, true);
  const ys = axis(srcH, dstH, false);
  const rowLen = dstW * channels;
  const out = new Uint8ClampedArray(rowLen * dstH);

  // Cache de duas linhas já reduzidas na horizontal, como o OpenCV.
  const rows = [new Int32Array(rowLen), new Int32Array(rowLen)];
  const rowOf = [-1, -1];
  // `keep` é a linha que o chamador ainda está usando: o espaço dela não pode ser reaproveitado.
  const horizontal = (sy: number, keep: number): Int32Array => {
    if (rowOf[0] === sy) return rows[0];
    if (rowOf[1] === sy) return rows[1];
    const slot = rowOf[0] === keep ? 1 : 0;
    const buf = rows[slot];
    rowOf[slot] = sy;
    const base = sy * srcW * channels;
    for (let dx = 0; dx < dstW; dx++) {
      const p0 = base + xs.i0[dx] * channels;
      const p1 = base + xs.i1[dx] * channels;
      const w0 = xs.a0[dx];
      const w1 = xs.a1[dx];
      const o = dx * channels;
      for (let c = 0; c < channels; c++) {
        buf[o + c] = src[p0 + c] * w0 + src[p1 + c] * w1;
      }
    }
    return buf;
  };

  for (let dy = 0; dy < dstH; dy++) {
    const r0 = horizontal(ys.i0[dy], -1);
    const r1 = horizontal(ys.i1[dy], ys.i0[dy]);
    const b0 = ys.a0[dy];
    const b1 = ys.a1[dy];
    const o = dy * rowLen;
    for (let i = 0; i < rowLen; i++) {
      const v = (((r0[i] >> 4) * b0) >> 16) + (((r1[i] >> 4) * b1) >> 16);
      out[o + i] = (v + 2) >> 2;
    }
  }
  return out;
}
