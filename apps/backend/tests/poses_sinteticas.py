"""Quadros `pose.v1` e vídeos sintéticos para os testes da F06-05 (#112). Nenhuma pessoa real."""

from __future__ import annotations

import gzip
import json
import os
from typing import Any

from senpai_schemas import COCO17_KEYPOINTS

PESOS = "c" * 64
OUTROS_PESOS = "d" * 64


def quadro(
    indice: int, *, largura: int = 640, altura: int = 480, pesos: str = PESOS, **mudancas: Any
) -> dict[str, Any]:
    keypoints = [{"name": nome, "x": 0.4 + i / 100, "y": 0.3, "conf": 0.9} for i, nome in enumerate(COCO17_KEYPOINTS)]
    documento: dict[str, Any] = {
        "schema_version": "pose.v1",
        "source_id": "camera-1",
        "frame_index": indice,
        "timestamp_ms": indice * 33.3,
        "image": {"width": largura, "height": altura},
        "model": {
            "name": "yolo26n-pose",
            "weights_sha256": pesos,
            "runtime": "webgpu",
            "precision": "fp32",
            "params": {"conf": 0.25, "imgsz": 640},
        },
        "persons": [{"person_index": 0, "score": 0.8, "bbox": [0.1, 0.1, 0.5, 0.9], "keypoints": keypoints}],
    }
    return documento | mudancas


def ndjson(quadros: list[dict[str, Any]]) -> bytes:
    return b"".join(json.dumps(q).encode() + b"\n" for q in quadros)


def ndjson_gzip(quadros: list[dict[str, Any]]) -> bytes:
    return gzip.compress(ndjson(quadros))


def mp4(tamanho: int = 150_000) -> bytes:
    return b"\x00\x00\x00\x18ftypisom" + os.urandom(tamanho - 12)


def webm(tamanho: int = 50_000) -> bytes:
    return b"\x1a\x45\xdf\xa3" + os.urandom(tamanho - 4)
