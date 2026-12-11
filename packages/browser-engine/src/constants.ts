/**
 * Parâmetros do YOLO26 Pose na predição, iguais aos de `tools/model/onnx_pose.py` e do ai-engine
 * (Ultralytics 8.4.230). Mudar qualquer um exige aprovação: mudam a pose.
 */
export const IMGSZ = 640;
/** Maior passo do YOLO26: a entrada do retângulo mínimo é múltipla dele. */
export const STRIDE = 32;
export const PAD_VALUE = 114;
export const CONF = 0.25;
/** PREDICT_IOU do Ultralytics 8.4.230. */
export const IOU = 0.5;
export const MAX_DET = 1000;
export const MAX_NMS = 30000;
export const NUM_KPTS = 17;
/** Caixa xywh, confiança da classe única e 17 x (x, y, conf). */
export const CHANNELS = 5 + NUM_KPTS * 3;

/** Nomes de entrada e saída do grafo exportado (bloco `exports.onnx` do manifest.json). */
export const INPUT_NAME = "images";
export const OUTPUT_NAME = "output0";

export const COCO17_KEYPOINTS = [
  "NOSE",
  "LEFT_EYE",
  "RIGHT_EYE",
  "LEFT_EAR",
  "RIGHT_EAR",
  "LEFT_SHOULDER",
  "RIGHT_SHOULDER",
  "LEFT_ELBOW",
  "RIGHT_ELBOW",
  "LEFT_WRIST",
  "RIGHT_WRIST",
  "LEFT_HIP",
  "RIGHT_HIP",
  "LEFT_KNEE",
  "RIGHT_KNEE",
  "LEFT_ANKLE",
  "RIGHT_ANKLE",
] as const;

export type KeypointName = (typeof COCO17_KEYPOINTS)[number];
