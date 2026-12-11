"""O arquivo de casos do motor do navegador está em dia com `onnx_pose.py` (F04-03, #71)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import make_ts_fixtures as mf
import onnx_pose as op


def test_versioned_reference_is_up_to_date() -> None:
    if not mf.REFERENCE.exists():
        pytest.fail(f"{mf.REFERENCE} ausente: rode tools/model/make_ts_fixtures.py")
    assert mf.REFERENCE.read_text(encoding="utf-8") == mf.dump(mf.build_reference())


def test_reference_is_deterministic_and_small() -> None:
    text = mf.dump(mf.build_reference())
    assert text == mf.dump(mf.build_reference())
    assert len(text.encode("utf-8")) < 400_000


def test_reference_has_no_image_or_weight_derived_data() -> None:
    data = json.loads(mf.dump(mf.build_reference()))
    assert data["pose_frame"]["frame"]["model"]["weights_sha256"] == "0" * 64
    assert set(data) == {
        "generator",
        "reference",
        "opencv",
        "numpy",
        "constants",
        "py_round",
        "letterbox",
        "resize_small",
        "resize_large",
        "normalize",
        "tensor",
        "nms",
        "decode",
        "pose_frame",
    }


def test_pattern_and_checksum() -> None:
    img = mf.pattern(2, 3, 3, 1)
    assert img.shape == (2, 3, 3)
    assert img.dtype == np.uint8
    assert img[0, 0].tolist() == [53, 154, 255]  # 53, 53 + 101, 53 + 202
    assert mf.fnv1a(b"") == 0x811C9DC5
    assert mf.fnv1a(b"a") == 0xE40C292C  # valor publicado do FNV-1a de 32 bits


def test_cases_exercise_edges() -> None:
    data = mf.build_reference()
    assert any(d["max_nms"] is not None and len(d["detections"]) > 0 for d in data["decode"])
    assert all(len(d["detections"]) > 0 for d in data["decode"])
    assert any(len(c["keep"]) < len(c["scores"]) for c in data["nms"])
    assert data["constants"]["IOU"] == op.IOU == 0.5
    assert op.MAX_NMS == 30000  # decode_case restaura a constante
