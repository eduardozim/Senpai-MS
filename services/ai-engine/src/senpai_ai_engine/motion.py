"""Pilares biomecânicos a partir de landmarks no formato do legado (Python puro).

Origem: legacy/streamlit/src/analytics/biomechanics.py:16-247 (BiomechanicsAnalyzer).
Regras, limiares e valores padrão preservados. A única diferença é numérica: o legado
usa numpy (float32 em parte das entradas e soma em pares na média); aqui é float64 com
``math``. A equivalência é verificada com tolerância absoluta de 1e-9.

Limitações do legado mantidas e documentadas (não corrigidas sem aprovação):
- fumikomi converte frames em ms assumindo 30 fps (33,3 ms/frame) qualquer que seja o fps;
- com YOLO, o "pé" é cópia do tornozelo (ver legacy_adapter);
- zanshin é a média da postura após o impacto (aproximação geométrica, PR-07).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

Landmarks = Mapping[str, Mapping[str, Any]]

MS_PER_FRAME_ASSUMED = 33.3
FUMIKOMI_WINDOW = 5
FUMIKOMI_MIN_VELOCITY = 0.005
FUMIKOMI_NEUTRAL_SCORE = 0.75
FUMIKOMI_TOLERANCE_MS = 150.0
POSTURE_TILT_OK_DEG = 10.0
POSTURE_TILT_RANGE_DEG = 25.0

_KANA = ("メ ", "コ ", "ド ", "ツ ", "メ", "コ", "ド", "ツ")


def _clip(v: float, lo: float, hi: float) -> float:
    return min(hi, max(lo, v))


def _norm(v: Sequence[float]) -> float:
    return math.sqrt(sum(c * c for c in v))


def calculate_angle_3d(p1: Sequence[float], p2: Sequence[float], p3: Sequence[float]) -> float:
    """Ângulo em graus no ponto p2."""
    v1 = [a - b for a, b in zip(p1, p2)]
    v2 = [a - b for a, b in zip(p3, p2)]
    n1, n2 = _norm(v1), _norm(v2)
    if n1 == 0 or n2 == 0:
        return 180.0
    cosine = sum(a * b for a, b in zip(v1, v2)) / (n1 * n2)
    return math.degrees(math.acos(_clip(cosine, -1.0, 1.0)))


def _normalize_strike_type(strike_type: str) -> str:
    st = str(strike_type)
    for k in _KANA:
        st = st.replace(k, "")
    return st.strip().upper()


def evaluate_target_impact(strike_type: str, landmarks: Landmarks | None) -> float:
    """Precisão geométrica do alvo, sem oponente (biomechanics.py:54-94).

    O ramo com oponente do legado delega à avaliação multimodal, ainda não portada.
    """
    if not landmarks:
        return 0.0
    wrist = landmarks.get("RIGHT_WRIST") or landmarks.get("LEFT_WRIST")
    if not wrist:
        return 0.5
    wrist_y = wrist["y"]
    st = _normalize_strike_type(strike_type)

    if st == "MEN":
        nose = landmarks.get("NOSE") or landmarks.get("RIGHT_EAR") or landmarks.get("LEFT_EAR")
        nose_y = nose["y"] if nose else 0.25
        score = max(0.0, 1.0 - abs(wrist_y - nose_y) * 2.5)
    elif st == "KOTE":
        elbow = landmarks.get("RIGHT_ELBOW") or landmarks.get("LEFT_ELBOW")
        shoulder = landmarks.get("RIGHT_SHOULDER") or landmarks.get("LEFT_SHOULDER")
        if elbow and shoulder:
            angle = calculate_angle_3d(
                (shoulder["x"], shoulder["y"], shoulder.get("z", 0.0)),
                (elbow["x"], elbow["y"], elbow.get("z", 0.0)),
                (wrist["x"], wrist["y"], wrist.get("z", 0.0)),
            )
            score = 1.0 - abs(155.0 - angle) / 60.0
        else:
            score = 0.70
    elif st == "DO":
        hip = landmarks.get("RIGHT_HIP") or landmarks.get("LEFT_HIP")
        hip_y = hip["y"] if hip else 0.60
        score = max(0.0, 1.0 - abs(wrist_y - hip_y) * 2.0)
    else:  # TSUKI e qualquer outro texto, como no legado
        shoulder = landmarks.get("RIGHT_SHOULDER") or landmarks.get("LEFT_SHOULDER")
        shoulder_y = shoulder["y"] if shoulder else 0.40
        score = max(0.0, 1.0 - abs(wrist_y - shoulder_y) * 3.0)
    return _clip(score, 0.0, 1.0)


def _foot(lm: Landmarks) -> Mapping[str, Any] | None:
    pt = lm.get("RIGHT_FOOT_INDEX") or lm.get("RIGHT_ANKLE") or lm.get("LEFT_FOOT_INDEX") or lm.get("LEFT_ANKLE")
    if not pt or "x" not in pt or "y" not in pt:
        return None
    return pt


def evaluate_fumikomi_sync(pose_history: Sequence[Landmarks | None], impact_frame: int) -> tuple[float, float]:
    """Sincronia pé-mão (Ki-Ken-Tai-Ichi). Devolve (nota, offset_ms) (biomechanics.py:137-183)."""
    if impact_frame >= len(pose_history) or impact_frame < FUMIKOMI_WINDOW:
        return 0.5, 0.0

    velocities: list[float] = []
    start = impact_frame - FUMIKOMI_WINDOW
    for f in range(start, min(impact_frame + FUMIKOMI_WINDOW + 1, len(pose_history))):
        lm = pose_history[f]
        foot = _foot(lm) if lm else None
        if foot is None or f == start or not pose_history[f - 1]:
            velocities.append(0.0)
            continue
        prev = _foot(pose_history[f - 1])  # type: ignore[arg-type]  # mypy não estreita item de lista; a guarda acima exclui None
        if prev is None:
            velocities.append(0.0)
            continue
        velocities.append(_norm((foot["x"] - prev["x"], foot["y"] - prev["y"])))

    if max(velocities) < FUMIKOMI_MIN_VELOCITY:
        return FUMIKOMI_NEUTRAL_SCORE, 0.0

    peak_offset = velocities.index(max(velocities)) - FUMIKOMI_WINDOW
    offset_ms = float(peak_offset * MS_PER_FRAME_ASSUMED)
    return max(0.0, 1.0 - abs(offset_ms) / FUMIKOMI_TOLERANCE_MS), offset_ms


def evaluate_posture(landmarks: Landmarks | None, camera_angle_deg: float | None = None) -> float:
    """Verticalidade da coluna, com compensação de perspectiva (biomechanics.py:185-227)."""
    if not landmarks:
        return 0.0
    shoulder = landmarks.get("RIGHT_SHOULDER") or landmarks.get("LEFT_SHOULDER")
    hip = landmarks.get("RIGHT_HIP") or landmarks.get("LEFT_HIP")
    if not shoulder or not hip:
        return 0.75
    spine = (shoulder["x"] - hip["x"], shoulder["y"] - hip["y"])
    norm_spine = _norm(spine)
    if norm_spine == 0:
        return 0.0
    cosine_tilt = (spine[0] * 0.0 + spine[1] * -1.0) / norm_spine
    tilt = math.degrees(math.acos(_clip(cosine_tilt, -1.0, 1.0)))
    if camera_angle_deg is not None:
        angle = _clip(float(camera_angle_deg), 15.0, 90.0)
        tilt = tilt / max(0.40, math.sin(math.radians(angle)))
    score = 1.0 - max(0.0, (tilt - POSTURE_TILT_OK_DEG) / POSTURE_TILT_RANGE_DEG)
    return _clip(score, 0.0, 1.0)


def evaluate_zanshin(pose_history: Sequence[Landmarks | None], impact_frame: int, end_frame: int) -> float:
    """Média da postura nos frames entre o impacto e o fim (biomechanics.py:229-247)."""
    if end_frame >= len(pose_history) or impact_frame >= end_frame:
        return 0.5
    scores = [evaluate_posture(lm) for lm in pose_history[impact_frame + 1:end_frame] if lm]
    if not scores:
        return 0.5
    return _clip(math.fsum(scores) / len(scores), 0.0, 1.0)
