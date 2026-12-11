import { IMGSZ, STRIDE } from "./constants";
import { pyMod, roundHalfEven } from "./pyMath";

/** Geometria do letterbox: imagem original (origH x origW) para a entrada do modelo (inH x inW). */
export interface Letterbox {
  readonly origH: number;
  readonly origW: number;
  readonly inH: number;
  readonly inW: number;
  readonly newW: number;
  readonly newH: number;
  readonly top: number;
  readonly bottom: number;
  readonly left: number;
  readonly right: number;
  readonly gainX: number;
  readonly gainY: number;
}

export function checkSize(height: number, width: number): void {
  if (!Number.isInteger(height) || !Number.isInteger(width) || height <= 0 || width <= 0) {
    throw new RangeError(`imagem vazia ou inválida: ${String(height)}x${String(width)}`);
  }
}

/**
 * Mesmo cálculo do LetterBox do Ultralytics e de `letterbox_params` em `onnx_pose.py`: centrado, lado
 * maior em `size`, e, com `rect` (padrão do ai-engine), padding só até o múltiplo de 32.
 */
export function letterboxParams(origH: number, origW: number, size: number = IMGSZ, rect = true): Letterbox {
  checkSize(origH, origW);
  const r = Math.min(size / origH, size / origW);
  const newW = Math.max(roundHalfEven(origW * r), 1);
  const newH = Math.max(roundHalfEven(origH * r), 1);
  let padW = size - newW;
  let padH = size - newH;
  if (rect) {
    padW = pyMod(padW, STRIDE);
    padH = pyMod(padH, STRIDE);
  }
  const dw = padW / 2;
  const dh = padH / 2;
  const top = roundHalfEven(dh - 0.1);
  const bottom = roundHalfEven(dh + 0.1);
  const left = roundHalfEven(dw - 0.1);
  const right = roundHalfEven(dw + 0.1);
  return {
    origH,
    origW,
    inH: newH + top + bottom,
    inW: newW + left + right,
    newW,
    newH,
    top,
    bottom,
    left,
    right,
    gainX: newW / origW,
    gainY: newH / origH,
  };
}
