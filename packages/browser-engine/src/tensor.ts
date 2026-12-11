import { IMGSZ, PAD_VALUE } from "./constants";
import { type Letterbox, letterboxParams } from "./letterbox";
import { type PixelData, resizeBilinear } from "./resize";

/** v / 255 em float32, como `astype(float32) / 255.0` no numpy. */
export const NORMALIZE: Float32Array = Float32Array.from({ length: 256 }, (_, v) => v / 255);

export interface Preprocessed {
  /** Entrada do modelo: RGB, NCHW, float32 em [0, 1], forma [1, 3, inH, inW]. */
  readonly tensor: Float32Array;
  readonly geo: Letterbox;
}

/**
 * Quadro RGBA (como o `ImageData` do navegador) para a entrada do modelo, igual a `preprocess` em
 * `onnx_pose.py`: letterbox (redimensionamento igual ao do OpenCV e borda 114) e normalização.
 */
export function preprocess(rgba: PixelData, width: number, height: number, rect = true, size = IMGSZ): Preprocessed {
  const geo = letterboxParams(height, width, size, rect);
  if (rgba.length !== width * height * 4) {
    throw new RangeError(`esperado RGBA ${String(width)}x${String(height)}, recebidos ${String(rgba.length)} valores`);
  }
  const resized =
    geo.newW === width && geo.newH === height ? rgba : resizeBilinear(rgba, width, height, 4, geo.newW, geo.newH);

  const plane = geo.inH * geo.inW;
  const tensor = new Float32Array(3 * plane).fill(NORMALIZE[PAD_VALUE]);
  for (let y = 0; y < geo.newH; y++) {
    const src = y * geo.newW * 4;
    const dst = (y + geo.top) * geo.inW + geo.left;
    for (let x = 0; x < geo.newW; x++) {
      const p = src + x * 4;
      const o = dst + x;
      tensor[o] = NORMALIZE[resized[p]];
      tensor[plane + o] = NORMALIZE[resized[p + 1]];
      tensor[2 * plane + o] = NORMALIZE[resized[p + 2]];
    }
  }
  return { tensor, geo };
}
