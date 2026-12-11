import type { PosePerson } from "../src/poseFrame";

/** Ligações do esqueleto COCO-17 (índices de COCO17_KEYPOINTS), as mesmas do desenho do Ultralytics. */
export const COCO_EDGES: readonly (readonly [number, number])[] = [
  [15, 13],
  [13, 11],
  [16, 14],
  [14, 12],
  [11, 12],
  [5, 11],
  [6, 12],
  [5, 6],
  [5, 7],
  [6, 8],
  [7, 9],
  [8, 10],
  [1, 2],
  [0, 1],
  [0, 2],
  [1, 3],
  [2, 4],
  [3, 5],
  [4, 6],
];

/** Confiança mínima de um ponto para ser desenhado. Só afeta o desenho; os dados não mudam. */
export const DRAW_MIN_CONF = 0.5;

export interface Drawing {
  readonly box: readonly [number, number, number, number];
  readonly points: readonly (readonly [number, number])[];
  readonly segments: readonly (readonly [number, number, number, number])[];
}

/** Coordenadas em pixels da imagem para desenhar uma pessoa do `pose.v1`. */
export function personDrawing(person: PosePerson, width: number, height: number, minConf = DRAW_MIN_CONF): Drawing {
  const kp = person.keypoints;
  const visible = kp.map((k) => k.conf >= minConf);
  const px = (i: number): readonly [number, number] => [kp[i].x * width, kp[i].y * height];
  const [x1, y1, x2, y2] = person.bbox;
  return {
    box: [x1 * width, y1 * height, x2 * width, y2 * height],
    points: kp.flatMap((_, i) => (visible[i] ? [px(i)] : [])),
    segments: COCO_EDGES.flatMap(([a, b]) => (visible[a] && visible[b] ? [[...px(a), ...px(b)] as const] : [])),
  };
}
