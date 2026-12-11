"""Pré e pós-processamento de referência do YOLO26 Pose em ONNX (F04-02, #68).

Especificação executável do que o navegador fará na F04-03 (packages/browser-engine). Reproduz o
Ultralytics 8.4.230 na predição como o ai-engine a usa (`rect=True`, padrão), com o ONNX de entrada dinâmica:

- letterbox centrado no retângulo mínimo: lado maior em 640 e padding só até o múltiplo de 32
  (`auto=True`; 1280x720 entra como 640x384), redimensionamento bilinear (cv2.INTER_LINEAR) e borda 114
  (`ultralytics/data/augment.py`, LetterBox). Com `rect=False`, a entrada é 640x640;
- BGR para RGB, HWC para CHW, float32 em [0, 1] (`engine/predictor.py`, preprocess);
- saída da cabeça tradicional (a mesma da predição no ai-engine): (1, 56, A) = caixa xywh, confiança e
  17 x (x, y, conf) para cada uma das A âncoras (8400 em 640x640);
- NMS como o Ultralytics (`utils/nms.py`, non_max_suppression com uma classe): confiança > 0,25, ordem
  decrescente de confiança, supressão quando o IoU passa de 0,5 (como `torchvision.ops.nms`), até 1000;
- volta às coordenadas da imagem original, com recorte nas bordas (`utils/ops.py`, scale_boxes e scale_coords).

Só numpy e OpenCV: nada aqui depende do onnxruntime.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from senpai_schemas import COCO17_KEYPOINTS, Keypoint, ModelInfo, Person, PoseFrame

IMGSZ = 640
STRIDE = 32  # maior passo do YOLO26
PAD_VALUE = 114
CONF = 0.25
IOU = 0.5  # PREDICT_IOU do Ultralytics 8.4.230
MAX_DET = 1000
MAX_NMS = 30000
NUM_KPTS = 17
CHANNELS = 5 + NUM_KPTS * 3  # caixa xywh, confiança da classe única, pontos


@dataclass(frozen=True)
class Letterbox:
    """Geometria do letterbox: imagem original (orig_h x orig_w) para a entrada do modelo (in_h x in_w)."""

    orig_h: int
    orig_w: int
    in_h: int
    in_w: int
    new_w: int
    new_h: int
    top: int
    bottom: int
    left: int
    right: int

    @property
    def gain_x(self) -> float:
        return self.new_w / self.orig_w

    @property
    def gain_y(self) -> float:
        return self.new_h / self.orig_h


def letterbox_params(orig_h: int, orig_w: int, size: int = IMGSZ, rect: bool = True) -> Letterbox:
    """Mesmo cálculo do LetterBox do Ultralytics (center=True, scaleup=True, auto=`rect`, stride 32)."""
    if orig_h <= 0 or orig_w <= 0:
        raise ValueError(f"imagem vazia: {orig_h}x{orig_w}")
    r = min(size / orig_h, size / orig_w)
    new_w, new_h = max(round(orig_w * r), 1), max(round(orig_h * r), 1)
    pad_w, pad_h = size - new_w, size - new_h
    if rect:  # retângulo mínimo: só o necessário para chegar ao múltiplo de 32
        pad_w, pad_h = pad_w % STRIDE, pad_h % STRIDE
    dw, dh = pad_w / 2, pad_h / 2
    top, bottom = round(dh - 0.1), round(dh + 0.1)
    left, right = round(dw - 0.1), round(dw + 0.1)
    in_h, in_w = new_h + top + bottom, new_w + left + right
    return Letterbox(orig_h, orig_w, in_h, in_w, new_w, new_h, top, bottom, left, right)


def letterbox(image_bgr: np.ndarray, size: int = IMGSZ, rect: bool = True) -> tuple[np.ndarray, Letterbox]:
    """Redimensiona mantendo a proporção e completa com borda 114 (retângulo mínimo ou `size` x `size`)."""
    if image_bgr.ndim != 3 or image_bgr.shape[2] != 3:
        raise ValueError(f"esperada imagem HxWx3, recebida {image_bgr.shape}")
    geo = letterbox_params(image_bgr.shape[0], image_bgr.shape[1], size, rect)
    img = image_bgr
    if (geo.orig_w, geo.orig_h) != (geo.new_w, geo.new_h):
        img = cv2.resize(img, (geo.new_w, geo.new_h), interpolation=cv2.INTER_LINEAR)
    img = cv2.copyMakeBorder(img, geo.top, geo.bottom, geo.left, geo.right, cv2.BORDER_CONSTANT, value=(PAD_VALUE,) * 3)
    return img, geo


def to_input_tensor(letterboxed_bgr: np.ndarray) -> np.ndarray:
    """BGR HWC uint8 para RGB NCHW float32 em [0, 1]."""
    rgb = letterboxed_bgr[..., ::-1]
    chw = np.ascontiguousarray(rgb.transpose(2, 0, 1))
    return (chw.astype(np.float32) / 255.0)[None]


def preprocess(image_bgr: np.ndarray, size: int = IMGSZ, rect: bool = True) -> tuple[np.ndarray, Letterbox]:
    img, geo = letterbox(image_bgr, size, rect)
    return to_input_tensor(img), geo


@dataclass(frozen=True)
class Detection:
    """Uma pessoa, em pixels da imagem original."""

    box: tuple[float, float, float, float]
    score: float
    keypoints: np.ndarray  # (17, 3): x, y, conf


def iou_matrix(box: np.ndarray, boxes: np.ndarray) -> np.ndarray:
    """IoU entre uma caixa xyxy e várias, com área (x2 - x1) * (y2 - y1), como o torchvision."""
    ix = np.clip(np.minimum(box[2], boxes[:, 2]) - np.maximum(box[0], boxes[:, 0]), 0, None)
    iy = np.clip(np.minimum(box[3], boxes[:, 3]) - np.maximum(box[1], boxes[:, 1]), 0, None)
    inter = ix * iy
    area = (box[2] - box[0]) * (box[3] - box[1])
    areas = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
    union = area + areas - inter
    return np.divide(inter, union, out=np.zeros_like(inter), where=union > 0)


def nms(boxes: np.ndarray, scores: np.ndarray, iou: float = IOU) -> np.ndarray:
    """NMS guloso: índices mantidos, em ordem decrescente de confiança; suprime IoU > `iou`."""
    order = np.argsort(-scores, kind="stable")
    keep: list[int] = []
    suppressed = np.zeros(len(order), dtype=bool)
    for pos, idx in enumerate(order):
        if suppressed[pos]:
            continue
        keep.append(int(idx))
        rest = order[pos + 1 :]
        suppressed[pos + 1 :] |= iou_matrix(boxes[idx], boxes[rest]) > iou
    return np.asarray(keep, dtype=np.int64)


def decode(
    output: np.ndarray,
    geo: Letterbox,
    conf: float = CONF,
    iou: float = IOU,
    max_det: int = MAX_DET,
) -> list[Detection]:
    """Saída (1, 56, A) da cabeça tradicional, com NMS, para detecções na imagem original."""
    if output.ndim != 3 or output.shape[0] != 1 or output.shape[1] != CHANNELS:
        raise ValueError(f"esperada saída (1, {CHANNELS}, A), recebida {output.shape}")
    cand = output[0].T.astype(np.float32, copy=False)  # (A, 56)
    cand = cand[cand[:, 4] > conf]
    if len(cand) > MAX_NMS:
        cand = cand[np.argsort(-cand[:, 4], kind="stable")[:MAX_NMS]]
    half_wh = cand[:, 2:4] / 2
    xyxy = np.concatenate((cand[:, :2] - half_wh, cand[:, :2] + half_wh), axis=1)
    keep = nms(xyxy, cand[:, 4], iou)[:max_det]
    rows = np.concatenate((xyxy[keep], cand[keep, 4:5], np.zeros((len(keep), 1), np.float32), cand[keep, 5:]), axis=1)

    pad_x, pad_y = np.float32(geo.left), np.float32(geo.top)
    gain_x, gain_y = np.float32(geo.gain_x), np.float32(geo.gain_y)
    w, h = np.float32(geo.orig_w), np.float32(geo.orig_h)

    boxes = rows[:, :4]
    boxes[:, 0::2] = np.clip((boxes[:, 0::2] - pad_x) / gain_x, 0, w)
    boxes[:, 1::2] = np.clip((boxes[:, 1::2] - pad_y) / gain_y, 0, h)

    kpts = rows[:, 6:].reshape(-1, NUM_KPTS, 3)
    kpts[..., 0] = np.clip((kpts[..., 0] - pad_x) / gain_x, 0, w)
    kpts[..., 1] = np.clip((kpts[..., 1] - pad_y) / gain_y, 0, h)

    return [
        Detection(
            box=(float(b[0]), float(b[1]), float(b[2]), float(b[3])),
            score=float(s),
            keypoints=k,
        )
        for b, s, k in zip(boxes, rows[:, 4], kpts)
    ]


def to_pose_frame(
    detections: list[Detection],
    geo: Letterbox,
    model_info: ModelInfo,
    source_id: str,
    frame_index: int,
    timestamp_ms: float,
) -> PoseFrame:
    """Detecções para `pose.v1`, com coordenadas normalizadas, como o ai-engine faz."""
    w, h = geo.orig_w, geo.orig_h
    persons = []
    for i, det in enumerate(detections):
        keypoints = tuple(
            Keypoint(name, float(px) / w, float(py) / h, float(c))
            for name, (px, py, c) in zip(COCO17_KEYPOINTS, det.keypoints.tolist())
        )
        x1, y1, x2, y2 = det.box
        persons.append(Person(i, det.score, (x1 / w, y1 / h, x2 / w, y2 / h), keypoints))
    return PoseFrame(source_id, frame_index, float(timestamp_ms), int(w), int(h), model_info, tuple(persons))
