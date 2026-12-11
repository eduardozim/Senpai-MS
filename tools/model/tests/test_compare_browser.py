"""Comparação da pose do navegador com o ONNX em Python (F04-05, #76), com dados sintéticos."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import compare_browser as cb

NAMES = ["NOSE", "LEFT_EYE", "RIGHT_EYE"]


def person(x: float, score: float = 0.9) -> dict[str, Any]:
    return {
        "person_index": 0,
        "score": score,
        "bbox": [x, 0.1, x + 0.2, 0.5],
        "keypoints": [{"name": n, "x": x + 0.01 * i, "y": 0.2, "conf": 0.8} for i, n in enumerate(NAMES)],
    }


def pose(persons: list[dict[str, Any]], width: int = 1000, height: int = 500) -> dict[str, Any]:
    return {"schema_version": "pose.v1", "image": {"width": width, "height": height}, "persons": persons}


def report(frames: list[dict[str, Any]], ua: str = "Mozilla/5.0 Chrome/159.0.0.0 Safari/537.36") -> dict[str, Any]:
    by_mode: dict[str, list[dict[str, Any]]] = {}
    for f in frames:
        by_mode.setdefault(f["mode"], []).append(f)
    gpu = {"vendor": "nvidia", "architecture": "lovelace"}
    results = [
        {"step": {"kind": "equivalence", "mode": m}, "status": "ok", "data": {"ready": {"gpu": gpu}, "frames": fs}}
        for m, fs in by_mode.items()
    ]
    results.append({"step": {"kind": "equivalence", "mode": "cpu"}, "status": "skipped", "reason": "x"})
    results.append({"step": {"kind": "performance"}, "status": "ok", "data": {}})
    return {
        "schema": "senpai.bench-report.v1",
        "environment": {"userAgent": ua},
        "model": {"sha256": "a" * 64},
        "results": results,
    }


def test_iou() -> None:
    assert cb.iou([0, 0, 1, 1], [0, 0, 1, 1]) == 1.0
    assert cb.iou([0, 0, 1, 1], [2, 2, 3, 3]) == 0.0
    assert cb.iou([0, 0, 2, 1], [1, 0, 3, 1]) == pytest.approx(1 / 3)
    assert cb.iou([0, 0, 0, 0], [0, 0, 0, 0]) == 0.0


def test_pairs_by_box_regardless_of_order() -> None:
    ref = [person(0.0), person(0.5)]
    got = [person(0.5), person(0.0), person(0.9)]
    assert cb.pair_persons(ref, got) == [(0, 1), (1, 0)]
    assert cb.pair_persons(ref, []) == []


def test_identical_frames_have_zero_difference() -> None:
    p = pose([person(0.1), person(0.6)])
    row = cb.compare_frames(p, copy.deepcopy(p))
    assert row == {
        "persons_ref": 2,
        "persons_got": 2,
        "paired": 2,
        "kp_px_max": 0.0,
        "kp_px_mean": 0.0,
        "conf_max": 0.0,
        "bbox_px_max": 0.0,
        "score_max": 0.0,
    }


def test_differences_in_pixels_of_the_original_frame() -> None:
    ref = pose([person(0.1)])
    got = copy.deepcopy(ref)
    got["persons"][0]["keypoints"][1]["x"] += 0.003  # 3 px em 1000
    got["persons"][0]["keypoints"][2]["y"] += 0.008  # 4 px em 500
    got["persons"][0]["keypoints"][0]["conf"] -= 0.05
    got["persons"][0]["bbox"][3] += 0.01  # 5 px em 500
    got["persons"][0]["score"] = 0.85
    row = cb.compare_frames(ref, got)
    assert row["kp_px_max"] == pytest.approx(4.0)
    assert row["kp_px_mean"] == pytest.approx(7.0 / 3)
    assert row["conf_max"] == pytest.approx(0.05)
    assert row["bbox_px_max"] == pytest.approx(5.0)
    assert row["score_max"] == pytest.approx(0.05)


def test_different_person_count_and_empty_frames() -> None:
    row = cb.compare_frames(pose([person(0.1), person(0.6)]), pose([person(0.1)]))
    assert (row["persons_ref"], row["persons_got"], row["paired"]) == (2, 1, 1)
    empty = cb.compare_frames(pose([]), pose([]))
    assert empty["kp_px_max"] is None and empty["kp_px_mean"] is None and empty["paired"] == 0


def test_rejects_mismatched_frames() -> None:
    with pytest.raises(ValueError, match="tamanhos"):
        cb.compare_frames(pose([]), pose([], width=10))
    swapped = pose([person(0.1)])
    swapped["persons"][0]["keypoints"].reverse()
    with pytest.raises(ValueError, match="fora de ordem"):
        cb.compare_frames(pose([person(0.1)]), swapped)


def test_browser_and_gpu_names() -> None:
    assert cb.browser_name("Mozilla/5.0 Chrome/159.0.0.0 Safari/537.36 Edg/159.0.1") == "Edge 159"
    assert cb.browser_name("Mozilla/5.0 Gecko/20100101 Firefox/150.0") == "Firefox 150"
    assert cb.browser_name("Mozilla/5.0 Chrome/159.0.0.0") == "Chrome 159"
    assert cb.browser_name("") == "navegador desconhecido"
    assert cb.gpu_name(None) == "—"
    assert cb.gpu_name({"vendor": "", "architecture": ""}) == "não informada"
    assert cb.gpu_name({"vendor": "amd", "architecture": "rdna-3"}) == "amd/rdna-3"


def test_report_rows_against_python_and_between_modes() -> None:
    ref_pose = pose([person(0.1)])
    reference = {"onnx_sha256": "a" * 64, "frames": [{"label": "q0", "expected": ref_pose}]}
    shifted = copy.deepcopy(ref_pose)
    shifted["persons"][0]["keypoints"][0]["x"] += 0.001
    frames = [
        {"label": "q0", "mode": "webgpu", "pose": shifted},
        {"label": "q0", "mode": "cpu", "pose": copy.deepcopy(ref_pose)},
        {"label": "extra", "mode": "cpu", "pose": ref_pose},
    ]
    rows = cb.compare_report(report(frames), reference)
    assert [(r["comparison"], r["frame"]) for r in rows] == [
        ("webgpu × Python", "q0"),
        ("cpu × Python", "q0"),
        ("cpu × Python", "extra"),
        ("webgpu × cpu", "q0"),
    ]
    assert rows[0]["kp_px_max"] == pytest.approx(1.0)
    assert rows[1]["kp_px_max"] == 0.0
    assert rows[2]["note"] == "quadro fora da referência"
    assert rows[3]["kp_px_max"] == pytest.approx(1.0)
    assert rows[0]["browser"] == "Chrome 159" and rows[0]["gpu"] == "nvidia/lovelace"
    with pytest.raises(ValueError, match="bench-report"):
        cb.compare_report({"schema": "outro"}, reference)


def test_markdown_table() -> None:
    rows = [
        {"browser": "Chrome 159", "gpu": "—", "comparison": "cpu × Python", "frame": "q", "note": "quadro fora da referência"},
        {
            "browser": "Chrome 159",
            "gpu": "nvidia/lovelace",
            "comparison": "webgpu × Python",
            "frame": "q0",
            **cb.compare_frames(pose([person(0.1), person(0.6)]), pose([person(0.1)])),
        },
    ]
    md = cb.to_markdown(rows)
    assert md.startswith("| Navegador | GPU |")
    assert "quadro fora da referência" in md
    assert "| 2 / 1 (1 pareadas) | 0.0000 |" in md
    empty = cb.to_markdown([{**rows[1], **cb.compare_frames(pose([]), pose([]))}])
    assert "| 0 / 0 | — | — | — | — | — |" in empty


def test_main_writes_table(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ref_pose = pose([person(0.1)])
    reference_path = tmp_path / "model-reference.json"
    reference_path.write_text(json.dumps({"onnx_sha256": "b" * 64, "frames": [{"label": "q0", "expected": ref_pose}]}))
    bench = tmp_path / "bench.json"
    bench.write_text(json.dumps(report([{"label": "q0", "mode": "webgpu", "pose": ref_pose}])))
    out = tmp_path / "tabela.md"
    assert cb.main([str(bench), "--reference", str(reference_path), "--out", str(out)]) == 0
    captured = capsys.readouterr()
    assert "outro .onnx" in captured.err
    assert out.read_text(encoding="utf-8") == captured.out
    assert "webgpu × Python" in captured.out


def test_main_without_reference(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cb.main([str(tmp_path / "x.json"), "--reference", str(tmp_path / "nada.json")]) == 2
    assert "referência ausente" in capsys.readouterr().err
