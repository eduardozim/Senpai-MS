import { CHANNELS, CONF, IOU, MAX_DET, MAX_NMS, NUM_KPTS } from "./constants";
import type { Letterbox } from "./letterbox";
import { argsortDesc, nms } from "./nms";
import { f32 } from "./pyMath";

/** Uma pessoa, em pixels da imagem original. */
export interface Detection {
  readonly box: readonly [number, number, number, number];
  readonly score: number;
  /** 17 x (x, y, conf), na ordem COCO. */
  readonly keypoints: Float32Array;
}

export interface DecodeOptions {
  readonly conf?: number;
  readonly iou?: number;
  readonly maxDet?: number;
  readonly maxNms?: number;
}

function clip(v: number, hi: number): number {
  return Math.min(Math.max(v, 0), hi);
}

/**
 * Saída (1, 56, A) da cabeça tradicional para detecções na imagem original, como `decode` em
 * `onnx_pose.py`: confiança > 0,25, no máximo 30000 candidatos, NMS com IoU 0,5, até 1000 pessoas,
 * volta pelo letterbox com recorte nas bordas. Contas em float32, como no numpy.
 */
export function decode(
  output: Float32Array,
  dims: readonly number[],
  geo: Letterbox,
  options: DecodeOptions = {},
): Detection[] {
  const { conf = CONF, iou = IOU, maxDet = MAX_DET, maxNms = MAX_NMS } = options;
  if (dims.length !== 3 || dims[0] !== 1 || dims[1] !== CHANNELS) {
    throw new RangeError(`esperada saída (1, ${String(CHANNELS)}, A), recebida (${dims.join(", ")})`);
  }
  const anchors = dims[2];
  if (output.length !== CHANNELS * anchors) {
    throw new RangeError(`esperados ${String(CHANNELS * anchors)} valores, recebidos ${String(output.length)}`);
  }
  const at = (channel: number, anchor: number): number => output[channel * anchors + anchor];

  const confThr = f32(conf);
  let cand: number[] = [];
  for (let a = 0; a < anchors; a++) if (at(4, a) > confThr) cand.push(a);
  const candScores = Float32Array.from(cand, (a) => at(4, a));
  if (cand.length > maxNms) {
    cand = argsortDesc(candScores)
      .slice(0, maxNms)
      .map((k) => cand[k]);
  }

  const n = cand.length;
  const boxes = new Float32Array(n * 4);
  const scores = new Float32Array(n);
  for (let k = 0; k < n; k++) {
    const a = cand[k];
    const halfW = f32(at(2, a) / 2);
    const halfH = f32(at(3, a) / 2);
    boxes[k * 4] = at(0, a) - halfW;
    boxes[k * 4 + 1] = at(1, a) - halfH;
    boxes[k * 4 + 2] = at(0, a) + halfW;
    boxes[k * 4 + 3] = at(1, a) + halfH;
    scores[k] = at(4, a);
  }
  const keep = nms(boxes, scores, iou).slice(0, maxDet);

  const padX = f32(geo.left);
  const padY = f32(geo.top);
  const gainX = f32(geo.gainX);
  const gainY = f32(geo.gainY);
  const w = f32(geo.origW);
  const h = f32(geo.origH);
  const toX = (v: number): number => clip(f32(f32(v - padX) / gainX), w);
  const toY = (v: number): number => clip(f32(f32(v - padY) / gainY), h);

  return keep.map((k) => {
    const a = cand[k];
    const keypoints = new Float32Array(NUM_KPTS * 3);
    for (let j = 0; j < NUM_KPTS; j++) {
      keypoints[j * 3] = toX(at(5 + j * 3, a));
      keypoints[j * 3 + 1] = toY(at(6 + j * 3, a));
      keypoints[j * 3 + 2] = at(7 + j * 3, a);
    }
    const b = k * 4;
    return {
      box: [toX(boxes[b]), toY(boxes[b + 1]), toX(boxes[b + 2]), toY(boxes[b + 3])],
      score: scores[k],
      keypoints,
    };
  });
}
