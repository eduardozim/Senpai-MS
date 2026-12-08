"""Converte ``pose.v1`` para o dicionário de landmarks usado pelo legado.

Origem: legacy/streamlit/src/vision/pose_detector.py:235-315
(PoseDetector._single_yolo_result_to_landmarks). Regras preservadas:

- descarta keypoint com conf < 0.20 ou com px <= 3 e py <= 3;
- sintetiza tornozelos (espelhando o outro, ou quadril + 35% da altura);
- copia tornozelo para FOOT_INDEX e HEEL (o YOLO não tem pés);
- espelha o pulso ausente a 0.02 (10 px) do outro;
- descarta a pessoa sem os dois ombros e os dois quadris.

Diferença: os pontos sintetizados são devolvidos em ``synthesized`` para que a análise
saiba o que não foi observado (PR-07). O dicionário em si é idêntico ao do legado.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from senpai_schemas import Person, PoseFrame

MIN_KEYPOINT_CONF = 0.20
EDGE_PX = 3
SYNTH_ANKLE_HIP_OFFSET = 0.35
SYNTH_ANKLE_VISIBILITY = 0.5
SYNTH_WRIST_DX = 0.02
SYNTH_WRIST_DPX = 10
# Tolerância para recuperar pixels inteiros a partir das coordenadas normalizadas.
_PX_SNAP = 1e-9


@dataclass(frozen=True)
class LegacyCandidate:
    person_index: int
    landmarks: dict[str, dict[str, Any]]
    synthesized: tuple[str, ...]


def _clip01(v: float) -> float:
    return min(1.0, max(0.0, v))


def _to_px(norm: float, size: int) -> float:
    value = norm * size
    nearest = round(value)
    return float(nearest) if abs(value - nearest) <= _PX_SNAP * max(1.0, abs(value)) else value


def person_to_legacy(person: Person, width: int, height: int) -> LegacyCandidate | None:
    """Landmarks no formato do legado, ou None se a pessoa seria descartada pelo legado."""
    w, h = width, height
    lm: dict[str, dict[str, Any]] = {}
    for kp in person.keypoints:
        px = _to_px(kp.x, w)
        py = _to_px(kp.y, h)
        if float(kp.conf) < MIN_KEYPOINT_CONF or (px <= EDGE_PX and py <= EDGE_PX):
            continue
        lm[kp.name] = {
            "x": _clip01(px / max(1, w)),
            "y": _clip01(py / max(1, h)),
            "z": 0.0,
            "visibility": float(kp.conf),
            "px": int(px),
            "py": int(py),
        }

    synthesized: list[str] = []
    if "RIGHT_ANKLE" not in lm and "LEFT_ANKLE" in lm:
        lm["RIGHT_ANKLE"] = dict(lm["LEFT_ANKLE"])
        synthesized.append("RIGHT_ANKLE")
    elif "LEFT_ANKLE" not in lm and "RIGHT_ANKLE" in lm:
        lm["LEFT_ANKLE"] = dict(lm["RIGHT_ANKLE"])
        synthesized.append("LEFT_ANKLE")
    elif "RIGHT_ANKLE" not in lm and "RIGHT_HIP" in lm:
        r_hip = lm["RIGHT_HIP"]
        lm["RIGHT_ANKLE"] = {
            "x": r_hip["x"],
            "y": min(1.0, r_hip["y"] + SYNTH_ANKLE_HIP_OFFSET),
            "z": 0.0,
            "visibility": SYNTH_ANKLE_VISIBILITY,
            "px": r_hip.get("px", 0),
            "py": min(h - 1, int(r_hip.get("py", 0) + SYNTH_ANKLE_HIP_OFFSET * h)),
        }
        lm["LEFT_ANKLE"] = dict(lm["RIGHT_ANKLE"])
        synthesized += ["RIGHT_ANKLE", "LEFT_ANKLE"]

    for side in ("RIGHT", "LEFT"):
        ankle = f"{side}_ANKLE"
        if ankle in lm:
            lm[f"{side}_FOOT_INDEX"] = dict(lm[ankle])
            lm[f"{side}_HEEL"] = dict(lm[ankle])
            synthesized += [f"{side}_FOOT_INDEX", f"{side}_HEEL"]

    r_wrist = lm.get("RIGHT_WRIST")
    l_wrist = lm.get("LEFT_WRIST")
    if r_wrist and not l_wrist:
        syn_l = dict(r_wrist)
        syn_l["x"] = _clip01(r_wrist["x"] - SYNTH_WRIST_DX)
        syn_l["px"] = max(0, r_wrist.get("px", 0) - SYNTH_WRIST_DPX)
        lm["LEFT_WRIST"] = syn_l
        synthesized.append("LEFT_WRIST")
    elif l_wrist and not r_wrist:
        syn_r = dict(l_wrist)
        syn_r["x"] = _clip01(l_wrist["x"] + SYNTH_WRIST_DX)
        syn_r["px"] = min(w - 1, l_wrist.get("px", 0) + SYNTH_WRIST_DPX)
        lm["RIGHT_WRIST"] = syn_r
        synthesized.append("RIGHT_WRIST")

    has_shoulders = "RIGHT_SHOULDER" in lm and "LEFT_SHOULDER" in lm
    has_hips = "RIGHT_HIP" in lm and "LEFT_HIP" in lm
    if not (has_shoulders and has_hips):
        return None
    return LegacyCandidate(person.person_index, lm, tuple(synthesized))


def frame_to_legacy(frame: PoseFrame) -> list[LegacyCandidate]:
    """Candidatos de um frame, na mesma ordem e com o mesmo filtro do legado."""
    out = []
    for person in frame.persons:
        cand = person_to_legacy(person, frame.width, frame.height)
        if cand is not None:
            out.append(cand)
    return out
