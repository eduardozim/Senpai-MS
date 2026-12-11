import { IOU } from "./constants";
import { f32 } from "./pyMath";

/** IoU em float32, com a mesma ordem de operações de `iou_matrix` em `onnx_pose.py` (como o torchvision). */
export function iou(boxes: Float32Array, i: number, j: number): number {
  const a = i * 4;
  const b = j * 4;
  const ix = Math.max(f32(Math.min(boxes[a + 2], boxes[b + 2]) - Math.max(boxes[a], boxes[b])), 0);
  const iy = Math.max(f32(Math.min(boxes[a + 3], boxes[b + 3]) - Math.max(boxes[a + 1], boxes[b + 1])), 0);
  const inter = f32(ix * iy);
  const areaA = f32(f32(boxes[a + 2] - boxes[a]) * f32(boxes[a + 3] - boxes[a + 1]));
  const areaB = f32(f32(boxes[b + 2] - boxes[b]) * f32(boxes[b + 3] - boxes[b + 1]));
  const union = f32(f32(areaA + areaB) - inter);
  return union > 0 ? f32(inter / union) : 0;
}

/** Índices em ordem decrescente de confiança; empates ficam na ordem original (argsort estável). */
export function argsortDesc(scores: Float32Array, indices?: readonly number[]): number[] {
  const order = indices ? [...indices] : Array.from(scores.keys());
  return order.sort((p, q) => scores[q] - scores[p]);
}

/**
 * NMS guloso, como `nms` em `onnx_pose.py`: caixas xyxy (n x 4), suprime quando o IoU passa de `iouThr`.
 * Devolve os índices mantidos, em ordem decrescente de confiança.
 */
export function nms(boxes: Float32Array, scores: Float32Array, iouThr: number = IOU): number[] {
  if (boxes.length !== scores.length * 4) {
    throw new RangeError(`esperadas ${String(scores.length * 4)} coordenadas, recebidas ${String(boxes.length)}`);
  }
  const thr = f32(iouThr);
  const order = argsortDesc(scores);
  const suppressed = new Uint8Array(order.length);
  const keep: number[] = [];
  for (let p = 0; p < order.length; p++) {
    if (suppressed[p]) continue;
    const idx = order[p];
    keep.push(idx);
    for (let q = p + 1; q < order.length; q++) {
      if (!suppressed[q] && iou(boxes, idx, order[q]) > thr) suppressed[q] = 1;
    }
  }
  return keep;
}
