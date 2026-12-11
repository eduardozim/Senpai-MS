import { COCO17_KEYPOINTS, type KeypointName } from "./constants";
import type { Detection } from "./decode";
import type { Letterbox } from "./letterbox";

/** Contrato `pose.v1` (packages/schemas/src/senpai_schemas/json/pose.v1.schema.json). */
export interface PoseKeypoint {
  readonly name: KeypointName;
  readonly x: number;
  readonly y: number;
  readonly conf: number;
}

export interface PosePerson {
  readonly person_index: number;
  readonly score: number;
  readonly bbox: readonly [number, number, number, number];
  readonly keypoints: readonly PoseKeypoint[];
}

export type PoseRuntime = "cuda" | "webgpu" | "cpu";

export interface PoseModel {
  readonly name: string;
  readonly weights_sha256: string;
  readonly runtime: PoseRuntime;
  readonly precision: "fp32" | "fp16";
  readonly params: Readonly<Record<string, number | string | boolean>>;
}

export interface PoseFrameV1 {
  readonly schema_version: "pose.v1";
  readonly source_id: string;
  readonly frame_index: number;
  readonly timestamp_ms: number;
  readonly image: { readonly width: number; readonly height: number };
  readonly model: PoseModel;
  readonly persons: readonly PosePerson[];
}

const SHA256 = /^[0-9a-f]{64}$/;

/** Confere os campos que o schema restringe e que vêm de fora do motor. */
export function checkFrameMeta(model: PoseModel, sourceId: string, frameIndex: number, timestampMs: number): void {
  if (sourceId.length === 0) throw new RangeError("source_id vazio");
  if (!Number.isInteger(frameIndex) || frameIndex < 0)
    throw new RangeError(`frame_index inválido: ${String(frameIndex)}`);
  if (!Number.isFinite(timestampMs) || timestampMs < 0) {
    throw new RangeError(`timestamp_ms inválido: ${String(timestampMs)}`);
  }
  if (model.name.length === 0) throw new RangeError("nome do modelo vazio");
  if (!SHA256.test(model.weights_sha256)) throw new RangeError("weights_sha256 deve ter 64 dígitos hexadecimais");
}

/** Detecções para `pose.v1`, com coordenadas normalizadas pela imagem original, como `to_pose_frame` em Python. */
export function toPoseFrame(
  detections: readonly Detection[],
  geo: Letterbox,
  model: PoseModel,
  sourceId: string,
  frameIndex: number,
  timestampMs: number,
): PoseFrameV1 {
  checkFrameMeta(model, sourceId, frameIndex, timestampMs);
  const w = geo.origW;
  const h = geo.origH;
  return {
    schema_version: "pose.v1",
    source_id: sourceId,
    frame_index: frameIndex,
    timestamp_ms: timestampMs,
    image: { width: w, height: h },
    model,
    persons: detections.map((det, i) => ({
      person_index: i,
      score: det.score,
      bbox: [det.box[0] / w, det.box[1] / h, det.box[2] / w, det.box[3] / h],
      keypoints: COCO17_KEYPOINTS.map((name, j) => ({
        name,
        x: det.keypoints[j * 3] / w,
        y: det.keypoints[j * 3 + 1] / h,
        conf: det.keypoints[j * 3 + 2],
      })),
    })),
  };
}
