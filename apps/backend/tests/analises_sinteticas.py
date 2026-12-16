"""Lutas sintéticas para os testes da F06-06 (#114): as mesmas cenas do `ai-engine` (`tests/match_scene.py`), em
`pose.v1`. Nenhuma pessoa real.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

_CENAS = Path(__file__).resolve().parents[3] / "services" / "ai-engine" / "tests"
if str(_CENAS) not in sys.path:
    sys.path.insert(0, str(_CENAS))

import match_scene

PESOS_CENA: str = match_scene.MODEL.weights_sha256
PERFIS_LEGADO = Path(__file__).resolve().parents[3] / "legacy" / "streamlit" / "config" / "calibration_profiles.json"


def quadros_luta(seed: int = 1, completa: bool = True) -> list[Any]:
    """Quadros `PoseFrame` de uma luta com golpes (a cena 1 tem dois golpes avaliados)."""
    return list(match_scene.random_scene(seed, complete=completa).frames)


def ndjson(quadros: list[Any]) -> bytes:
    return b"".join(json.dumps(q.to_dict()).encode() + b"\n" for q in quadros)
