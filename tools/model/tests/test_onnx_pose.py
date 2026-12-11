"""Testes do pré e pós-processamento de referência do YOLO26 em ONNX (F04-02, #68)."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import onnx_pose as op
from senpai_schemas import COCO17_KEYPOINTS, ModelInfo

SHAPES = [(1080, 810), (810, 1080), (720, 1280), (480, 640), (640, 640), (1, 3000), (3000, 1), (101, 333), (2, 2)]


# --- letterbox ---------------------------------------------------------------------------------------


def test_letterbox_params_bus_portrait_square() -> None:
    geo = op.letterbox_params(1080, 810, rect=False)
    assert (geo.new_w, geo.new_h) == (480, 640)
    assert (geo.left, geo.right, geo.top, geo.bottom) == (80, 80, 0, 0)
    assert (geo.in_h, geo.in_w) == (640, 640)
    assert geo.gain_x == pytest.approx(480 / 810)
    assert geo.gain_y == pytest.approx(640 / 1080)


def test_letterbox_params_rect_is_default_and_minimal() -> None:
    bus = op.letterbox_params(1080, 810)  # 480 já é múltiplo de 32: sem padding
    assert (bus.in_h, bus.in_w, bus.left, bus.right) == (640, 480, 0, 0)
    hd = op.letterbox_params(720, 1280)  # 360 vai a 384: 12 em cima e 12 embaixo
    assert (hd.in_h, hd.in_w, hd.top, hd.bottom) == (384, 640, 12, 12)


@pytest.mark.parametrize(("h", "w"), [(101, 333), (333, 101), (2, 2), (1, 3000)])
def test_letterbox_params_rect_input_is_multiple_of_stride(h: int, w: int) -> None:
    geo = op.letterbox_params(h, w)
    assert geo.in_h % op.STRIDE == 0
    assert geo.in_w % op.STRIDE == 0
    assert max(geo.in_h, geo.in_w) == 640


def test_letterbox_params_odd_padding_goes_to_bottom_right() -> None:
    geo = op.letterbox_params(101, 333, rect=False)
    assert geo.new_w == 640
    assert geo.top + geo.new_h + geo.bottom == 640
    assert geo.bottom - geo.top in (0, 1)


@pytest.mark.parametrize(("h", "w"), [(0, 10), (10, 0), (-1, 5)])
def test_letterbox_params_rejects_empty(h: int, w: int) -> None:
    with pytest.raises(ValueError, match="imagem vazia"):
        op.letterbox_params(h, w)


@pytest.mark.parametrize("rect", [True, False])
@pytest.mark.parametrize(("h", "w"), SHAPES)
def test_letterbox_matches_ultralytics(h: int, w: int, rect: bool) -> None:
    augment = pytest.importorskip("ultralytics.data.augment")
    rng = np.random.default_rng(h * 7919 + w)
    img = rng.integers(0, 256, (h, w, 3), dtype=np.uint8)
    expected = augment.LetterBox((640, 640), auto=rect, stride=32)(image=img)
    got, geo = op.letterbox(img, rect=rect)
    assert got.shape == (geo.in_h, geo.in_w, 3)
    assert np.array_equal(got, expected)
    assert (geo.orig_h, geo.orig_w) == (h, w)


def test_letterbox_same_size_is_not_resized_and_pad_is_114() -> None:
    img = np.full((640, 320, 3), 7, dtype=np.uint8)
    got, geo = op.letterbox(img, rect=False)
    assert (geo.new_w, geo.new_h) == (320, 640)
    assert np.all(got[:, : geo.left] == 114)
    assert np.all(got[:, geo.left : geo.left + 320] == 7)


@pytest.mark.parametrize("shape", [(10, 10), (10, 10, 4), (10, 10, 1)])
def test_letterbox_rejects_non_bgr(shape: tuple[int, ...]) -> None:
    with pytest.raises(ValueError, match="HxWx3"):
        op.letterbox(np.zeros(shape, dtype=np.uint8))


def test_to_input_tensor_is_rgb_nchw_unit_range() -> None:
    img = np.zeros((2, 3, 3), dtype=np.uint8)
    img[..., 0] = 255  # azul em BGR
    t = op.to_input_tensor(img)
    assert t.shape == (1, 3, 2, 3)
    assert t.dtype == np.float32
    assert np.all(t[0, 2] == 1.0)  # azul vai para o último canal (RGB)
    assert np.all(t[0, :2] == 0.0)
    assert t.flags["C_CONTIGUOUS"]


def test_preprocess_returns_tensor_and_geometry() -> None:
    t, geo = op.preprocess(np.zeros((480, 640, 3), dtype=np.uint8))
    assert t.shape == (1, 3, 480, 640)  # retângulo mínimo: 480 já é múltiplo de 32
    assert (geo.top, geo.bottom) == (0, 0)
    t, geo = op.preprocess(np.zeros((480, 640, 3), dtype=np.uint8), rect=False)
    assert t.shape == (1, 3, 640, 640)
    assert (geo.top, geo.bottom) == (80, 80)


# --- NMS ---------------------------------------------------------------------------------------------


def test_iou_matrix_values_and_zero_area() -> None:
    box = np.array([0, 0, 10, 10], np.float32)
    boxes = np.array([[0, 0, 10, 10], [5, 0, 15, 10], [20, 20, 30, 30], [3, 3, 3, 3]], np.float32)
    assert op.iou_matrix(box, boxes).tolist() == pytest.approx([1.0, 50 / 150, 0.0, 0.0])
    empty = np.array([1, 1, 1, 1], np.float32)
    assert op.iou_matrix(empty, empty[None]).tolist() == [0.0]  # união zero não divide


def test_nms_suppresses_only_above_threshold() -> None:
    boxes = np.array([[0, 0, 10, 10], [5, 0, 15, 10], [0, 0, 10, 9]], np.float32)
    scores = np.array([0.9, 0.8, 0.7], np.float32)
    # IoU(0, 2) = 0,9 > 0,5: suprimida; IoU(0, 1) = 1/3: mantida
    assert op.nms(boxes, scores, 0.5).tolist() == [0, 1]
    # limiar exatamente igual ao IoU não suprime
    assert op.nms(boxes[:2], scores[:2], 1 / 3).tolist() == [0, 1]


def test_nms_orders_by_score_and_handles_empty() -> None:
    boxes = np.array([[0, 0, 1, 1], [5, 5, 6, 6]], np.float32)
    assert op.nms(boxes, np.array([0.3, 0.6], np.float32)).tolist() == [1, 0]
    assert op.nms(np.zeros((0, 4), np.float32), np.zeros(0, np.float32)).tolist() == []


@pytest.mark.parametrize("seed", range(5))
def test_nms_matches_torchvision(seed: int) -> None:
    torch = pytest.importorskip("torch")
    torchvision = pytest.importorskip("torchvision")
    rng = np.random.default_rng(seed)
    xy = rng.uniform(0, 600, (300, 2)).astype(np.float32)
    wh = rng.uniform(5, 120, (300, 2)).astype(np.float32)
    boxes = np.concatenate((xy, xy + wh), axis=1)
    scores = rng.uniform(0, 1, 300).astype(np.float32)
    expected = torchvision.ops.nms(torch.from_numpy(boxes), torch.from_numpy(scores), 0.5).numpy()
    assert op.nms(boxes, scores, 0.5).tolist() == expected.tolist()


# --- decodificação -----------------------------------------------------------------------------------


def raw_output(rows: list[list[float]], anchors: int = 8) -> np.ndarray:
    """Monta uma saída (1, 56, A) a partir de linhas (xywh, conf, 51 pontos); o resto fica com conf 0."""
    out = np.zeros((anchors, op.CHANNELS), np.float32)
    for i, row in enumerate(rows):
        out[i, : len(row)] = row
    return out.T[None]


def person_row(cx: float, cy: float, w: float, h: float, conf: float, kpt: tuple[float, float, float]) -> list[float]:
    return [cx, cy, w, h, conf, *(list(kpt) * op.NUM_KPTS)]


def test_decode_rejects_wrong_shape() -> None:
    geo = op.letterbox_params(640, 640)
    with pytest.raises(ValueError, match="56"):
        op.decode(np.zeros((1, 1000, 57), np.float32), geo)
    with pytest.raises(ValueError):
        op.decode(np.zeros((56, 10), np.float32), geo)
    with pytest.raises(ValueError):
        op.decode(np.zeros((2, 56, 10), np.float32), geo)


def test_decode_without_candidates_returns_empty() -> None:
    geo = op.letterbox_params(480, 640, rect=False)
    out = raw_output([person_row(100, 100, 50, 50, op.CONF, (1, 1, 1))])  # conf igual ao limiar não passa
    assert op.decode(out, geo) == []


def test_decode_maps_back_to_original_image() -> None:
    geo = op.letterbox_params(480, 640, rect=False)  # padding de 80 em cima e embaixo, ganho 1
    out = raw_output([person_row(320, 320, 100, 200, 0.9, (330, 180, 0.7))])
    (det,) = op.decode(out, geo)
    assert det.box == pytest.approx((270, 140, 370, 340))
    assert det.score == pytest.approx(0.9)
    assert det.keypoints.shape == (op.NUM_KPTS, 3)
    assert det.keypoints[0].tolist() == pytest.approx([330, 100, 0.7])


def test_decode_maps_back_from_rect_input() -> None:
    geo = op.letterbox_params(720, 1280)  # entrada 384x640: ganho 0,5 e 12 de padding em cima
    out = raw_output([person_row(320, 112, 40, 80, 0.9, (100, 62, 0.5))])
    (det,) = op.decode(out, geo)
    assert det.box == pytest.approx((600, 120, 680, 280))
    assert det.keypoints[0].tolist() == pytest.approx([200, 100, 0.5])


def test_decode_scales_and_clips_to_image() -> None:
    geo = op.letterbox_params(1280, 1280)  # ganho 0,5, sem padding
    out = raw_output([person_row(10, 630, 40, 40, 0.8, (650, -5, 0.2))])
    (det,) = op.decode(out, geo)
    assert det.box == pytest.approx((0, 1220, 60, 1280))
    assert det.keypoints[0].tolist() == pytest.approx([1280, 0, 0.2])


def test_decode_applies_nms_and_max_det() -> None:
    geo = op.letterbox_params(640, 640)
    rows = [
        person_row(100, 100, 50, 50, 0.6, (0, 0, 0)),
        person_row(102, 100, 50, 50, 0.9, (0, 0, 0)),  # sobrepõe a primeira: ela é suprimida
        person_row(400, 400, 50, 50, 0.5, (0, 0, 0)),
    ]
    dets = op.decode(raw_output(rows), geo)
    assert [d.score for d in dets] == pytest.approx([0.9, 0.5])
    assert len(op.decode(raw_output(rows), geo, max_det=1)) == 1
    assert len(op.decode(raw_output(rows), geo, iou=0.99)) == 3


def test_decode_caps_candidates_before_nms(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(op, "MAX_NMS", 2)
    geo = op.letterbox_params(640, 640)
    rows = [person_row(100 * i + 50, 50, 20, 20, 0.3 + 0.1 * i, (0, 0, 0)) for i in range(4)]
    dets = op.decode(raw_output(rows), geo)
    assert [d.score for d in dets] == pytest.approx([0.6, 0.5])


# --- pose.v1 -----------------------------------------------------------------------------------------


def test_to_pose_frame_normalizes_like_ai_engine() -> None:
    geo = op.letterbox_params(480, 640, rect=False)
    (det,) = op.decode(raw_output([person_row(320, 320, 100, 200, 0.9, (330, 180, 0.7))]), geo)
    info = ModelInfo("yolo26n-pose", "a" * 64, "cpu", "fp32", {"conf": 0.25})
    frame = op.to_pose_frame([det], geo, info, "cam0", 3, 40.0)
    assert (frame.width, frame.height, frame.frame_index, frame.timestamp_ms) == (640, 480, 3, 40.0)
    (person,) = frame.persons
    assert person.person_index == 0
    assert person.bbox == pytest.approx((270 / 640, 140 / 480, 370 / 640, 340 / 480))
    assert [k.name for k in person.keypoints] == list(COCO17_KEYPOINTS)
    assert (person.keypoints[0].x, person.keypoints[0].y) == pytest.approx((330 / 640, 100 / 480))
    assert frame.to_dict()["schema_version"] == "pose.v1"


def test_to_pose_frame_without_detections() -> None:
    geo = op.letterbox_params(480, 640, rect=False)
    info = ModelInfo("yolo26n-pose", "a" * 64, "cpu", "fp32", {})
    assert op.to_pose_frame([], geo, info, "cam0", 0, 0.0).persons == ()
