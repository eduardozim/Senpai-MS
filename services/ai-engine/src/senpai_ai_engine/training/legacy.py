"""Análise do modo treino idêntica ao legado, para a equivalência (AC-01). Requer numpy.

Transcrição de ``TrainingAnalyzer`` (training_analyzer.py:774-2357), ``measure_kikentai``
(training_feedback.py:131-199) e do trecho de ``_finish_training_analysis`` (pipeline.py:1214-1270)
que detecta os golpes de cada praticante, com o diagnóstico pedagógico de ``generate_pedagogical_feedback``
(``diagnosis.build_diagnosis``). Ficam de fora textos e apresentação: justificativas, nomes, papéis,
princípios, fontes, perfil cinestésico, vídeo anotado e cache.

Os achados G1-G9 (docs/F03-desacoplamento.md) são reproduzidos aqui de propósito, inclusive o
"válido, nota 85" de todo golpe (G1): ele não entra no resultado porque é texto fixo, sem cálculo.
O classificador treinado de modalidade não é portado (G4, ADR 0003): ``model_prediction`` do
legado é sempre ``None`` aqui, como no legado sem modelo ativo.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from ..strikes.spotter import EventSpotter, StrikeEvent
from .diagnosis import build_diagnosis, legacy_lists, load_catalog, modality_meta
from .modalities import DEFAULT_CADENCE_RANGE, FUMIKOMI_MODALITIES, KIKENTAI_MIN_MEASURED_FRACTION, MODALITIES

Pose = Mapping[str, Any] | None
History = Sequence[Pose]

MANUAL_SELECT = "MANUAL_SELECT"
AUTO_DETECTED = "AUTO_DETECTED"
MODEL_METHOD = "MODELO"
MIN_VALID_POSES = 10   # pipeline.py:1226: praticante com menos poses não tem golpes detectados


# --- Tempo ------------------------------------------------------------------------------------

def format_mmss(seconds: float) -> str:
    sec = max(0, round(float(seconds or 0.0)))
    hrs = sec // 3600
    mins = (sec % 3600) // 60
    rem = sec % 60
    if hrs > 0:
        return f"{hrs:02d}:{mins:02d}:{rem:02d}"
    return f"{mins:02d}:{rem:02d}"


def parse_mmss(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return max(0.0, float(value))
    raw = str(value).strip()
    if not raw:
        return default
    if ":" in raw:
        parts = [p.strip() for p in raw.split(":")]
        try:
            if len(parts) == 2:
                return max(0.0, int(parts[0]) * 60.0 + float(parts[1]))
            elif len(parts) == 3:
                return max(0.0, int(parts[0]) * 3600.0 + int(parts[1]) * 60.0 + float(parts[2]))
        except Exception:  # noqa: BLE001 - fidelidade ao legado: qualquer falha vira o padrão
            return default
    clean = re.sub(r"[^\d.]", "", raw)
    try:
        return max(0.0, float(clean)) if clean else default
    except Exception:  # noqa: BLE001 - fidelidade ao legado: qualquer falha vira o padrão
        return default


def strike_frame_and_sec(strike: StrikeEvent, fps: float) -> tuple[int, float]:
    """``_extract_strike_frame_and_sec`` para golpes do detector (sempre com ``impact_frame``)."""
    fps_safe = max(1.0, float(fps or 30.0))
    f_idx = int(strike.impact_frame)
    return f_idx, round(f_idx / fps_safe, 2)


def repetition_timeline(strikes: Sequence[StrikeEvent], fps: float) -> list[dict[str, Any]]:
    out = []
    for i, s in enumerate(strikes):
        f_idx, sec = strike_frame_and_sec(s, fps)
        out.append({
            "repetition": i + 1,
            "timestamp": s.timestamp_impact,
            "timestamp_seconds": sec,
            "impact_frame": f_idx,
            "technique": s.type,
        })
    return out


# --- Identificação da modalidade pela regra fixa ----------------------------------------------

def movement_energy(poses: Sequence[Mapping[str, Any]], keypoints: Sequence[str]) -> float:
    if len(poses) < 2:
        return 0.0
    displacements = []
    for i in range(1, len(poses)):
        p_prev, p_curr = poses[i - 1], poses[i]
        if not p_prev or not p_curr:
            continue
        for kp in keypoints:
            if kp in p_prev and kp in p_curr:
                dx = p_curr[kp]["x"] - p_prev[kp]["x"]
                dy = p_curr[kp]["y"] - p_prev[kp]["y"]
                displacements.append(math.sqrt(dx * dx + dy * dy))
    return float(np.mean(displacements) * 100.0) if displacements else 0.0


def detect_modality(
    primary: History,
    secondary: History | None,
    strike_types: Sequence[str],
    fps: float,
    has_sonkyo: bool = False,
) -> tuple[str, float]:
    """``detect_training_modality``: (modalidade, confiança escrita à mão, G3)."""
    valid_prim = [p for p in primary if p]
    valid_sec = [p for p in (secondary or []) if p]
    num_practitioners = 2 if len(valid_sec) >= max(5, len(valid_prim) * 0.25) else 1
    num_strikes = len(strike_types)
    duration_sec = max(1.0, len(primary) / max(1.0, fps))
    strikes_per_minute = (num_strikes / duration_sec) * 60.0

    wrist_energy = movement_energy(valid_prim, ["RIGHT_WRIST", "LEFT_WRIST"])
    foot_energy = movement_energy(valid_prim, ["RIGHT_ANKLE", "LEFT_ANKLE"])

    if num_practitioners == 1:
        if wrist_energy > foot_energy * 0.80 or strikes_per_minute >= 18:
            return "suburi", 0.92
        return "ashi_sabaki", 0.88

    min_kiri_strikes = 8 if duration_sec >= 25.0 else max(3, int(duration_sec * 0.35))
    if strikes_per_minute >= 40 and num_strikes >= min_kiri_strikes:
        return "kirikaeshi", 0.90
    if strikes_per_minute >= 32:
        return "kakari_geiko", 0.85
    if 18 <= strikes_per_minute < 32:
        return "uchikomi_geiko", 0.82
    if has_sonkyo and 6 <= strikes_per_minute < 20:
        return "shiai_geiko", 0.88
    if has_sonkyo and strikes_per_minute < 6:
        return "shinsa", 0.84
    if 8 <= strikes_per_minute < 18:
        types = {str(t).upper() for t in strike_types}
        if len(types) >= 2 or foot_energy >= 0.45:
            return "waza_geiko", 0.84
        return "kihon", 0.80
    if num_strikes > 0:
        return "ji_geiko", 0.78
    return "ashi_sabaki", 0.70


# --- Ki-Ken-Tai-Ichi (training_feedback.py) -------------------------------------------------

def _pt(lm: Pose, *names: str) -> np.ndarray | None:
    if not lm:
        return None
    for n in names:
        p = lm.get(n)
        if p and "x" in p and "y" in p:
            return np.array([float(p["x"]), float(p["y"])])
    return None


def _torso_length(lm: Pose) -> float | None:
    sh = [p for p in (_pt(lm, "LEFT_SHOULDER"), _pt(lm, "RIGHT_SHOULDER")) if p is not None]
    hp = [p for p in (_pt(lm, "LEFT_HIP"), _pt(lm, "RIGHT_HIP")) if p is not None]
    if not sh or not hp:
        return None
    d = float(np.linalg.norm(np.mean(sh, axis=0) - np.mean(hp, axis=0)))
    return d if d > 1e-4 else None


def measure_kikentai(pose_history: History, impact_idx: int, fps: float = 30.0) -> tuple[float, float] | None:
    """(diferença pé x espada em ms, nota 0-100) ou None quando não dá para medir."""
    fps = max(1.0, float(fps or 30.0))
    n = len(pose_history)
    if not (0 <= impact_idx < n):
        return None
    win = max(3, int(round(0.25 * fps)))
    start, end = max(0, impact_idx - win), min(n - 1, impact_idx + win)
    feet, torsos = [], []
    for f in range(start, end + 1):
        lm = pose_history[f]
        feet.append(_pt(lm, "RIGHT_FOOT_INDEX", "RIGHT_ANKLE", "RIGHT_HEEL"))
        t = _torso_length(lm)
        if t:
            torsos.append(t)
    valid = sum(1 for p in feet if p is not None)
    if valid < 0.6 * len(feet) or not torsos:
        return None
    scale = float(np.median(torsos))
    speeds = []
    for i in range(1, len(feet)):
        a, b = feet[i - 1], feet[i]
        speeds.append(float(np.linalg.norm(b - a)) / scale * fps if a is not None and b is not None else 0.0)
    if not speeds:
        return None
    peak = int(np.argmax(speeds))
    if speeds[peak] < 1.0:
        return None
    landing = None
    for i in range(peak + 1, len(speeds)):
        if speeds[i] < 0.25 * speeds[peak]:
            landing = i
            break
    if landing is None:
        return None
    landing_frame = start + landing
    offset_ms = (landing_frame - impact_idx) * 1000.0 / fps
    score = float(np.clip(1.0 - max(0.0, abs(offset_ms) - 30.0) / 150.0, 0.0, 1.0)) * 100.0
    return round(offset_ms, 1), round(score, 1)


# --- Pilares ------------------------------------------------------------------------------------

def _pillar_dict(mov: float, prec: float, const: float, mov_sub: dict[str, float], prec_sub: dict[str, float],
                 const_sub: dict[str, float], cadence: float, std: float, reps: int,
                 rep_details: list[dict[str, Any]], nao_medidos: list[dict[str, str]]) -> dict[str, Any]:
    """``TrainingPillarMetrics.to_dict`` (sem os apelidos ``forma`` e sem o diagnóstico)."""
    mov_val = mov if (mov is not None and mov > 0) else 0.0
    m = round(float(np.clip(mov_val, 0.0, 100.0)), 1)
    p = round(float(np.clip(prec, 0.0, 100.0)), 1)
    c = round(float(np.clip(const, 0.0, 100.0)), 1)
    return {
        "rep_details": list(rep_details),
        "nao_medidos": list(nao_medidos),
        "overall_score": round((m * 0.35) + (p * 0.35) + (c * 0.30), 1),
        "movimentacao": m,
        "precisao": p,
        "constancia": c,
        "movimentacao_submetrics": mov_sub,
        "precisao_submetrics": prec_sub,
        "constancia_submetrics": const_sub,
        "cadence_cpm": round(float(cadence), 1),
        "cadence_std_dev_seconds": round(float(std), 3),
        "total_repetitions": reps,
    }


def pillar_metrics(
    pose_history: History,
    strikes: Sequence[StrikeEvent],
    modality_key: str,
    fps: float = 30.0,
    presence_duration_seconds: float | None = None,
    frame_offset: int = 0,
) -> dict[str, Any]:
    """``calculate_pillar_metrics`` com as notas padrão do legado (G2)."""
    valid_poses = [p for p in pose_history if p]
    if not valid_poses:
        return _pillar_dict(50, 50, 50, {}, {}, {}, 0, 0, 0, [], [])

    posture_scores, shoulder_scores, heel_scores, furi_scores = [], [], [], []
    for lm in valid_poses:
        if "LEFT_SHOULDER" in lm and "LEFT_HIP" in lm:
            tilt = abs(lm["LEFT_SHOULDER"]["x"] - lm["LEFT_HIP"]["x"])
            posture_scores.append(max(0.0, 1.0 - (tilt * 4.0)))
        if "LEFT_SHOULDER" in lm and "RIGHT_SHOULDER" in lm:
            diff_y = abs(lm["LEFT_SHOULDER"]["y"] - lm["RIGHT_SHOULDER"]["y"])
            shoulder_scores.append(max(0.0, 1.0 - (diff_y * 8.0)))
        if "LEFT_ANKLE" in lm and "RIGHT_ANKLE" in lm:
            heel_diff = abs(lm["LEFT_ANKLE"]["y"] - lm["RIGHT_ANKLE"]["y"])
            heel_scores.append(max(0.0, 1.0 - (heel_diff * 3.0)))
        if "RIGHT_WRIST" in lm and "NOSE" in lm:
            furi_scores.append(max(0.0, 1.0 - (lm["RIGHT_WRIST"]["y"] - lm["NOSE"]["y"])))  # G5: sem teto

    score_postura = float(np.mean(posture_scores)) * 100.0 if posture_scores else 75.0
    score_ombros = float(np.mean(shoulder_scores)) * 100.0 if shoulder_scores else 80.0
    score_pes = float(np.mean(heel_scores)) * 100.0 if heel_scores else 78.0
    score_amplitude = float(np.mean(furi_scores)) * 100.0 if furi_scores else 72.0
    movimentacao = (score_postura * 0.35) + (score_ombros * 0.25) + (score_pes * 0.20) + (score_amplitude * 0.20)
    mov_sub = {
        "verticalidade_coluna": round(score_postura, 1),
        "nivelamento_ombros": round(score_ombros, 1),
        "alinhamento_base_pes": round(score_pes, 1),
        "amplitude_furikaburi": round(score_amplitude, 1),
    }

    target_scores: list[float] = []
    kikentai_scores: list[float] = []
    center_scores: list[float] = []
    rep_details: list[dict[str, Any]] = []
    nao_medidos: list[dict[str, str]] = []
    fps_safe = max(1.0, float(fps or 30.0))
    uses_fumikomi = modality_key in FUMIKOMI_MODALITIES
    furi_window = max(3, int(round(0.6 * fps_safe)))

    for i_st, st in enumerate(strikes):
        f_raw = st.impact_frame
        f_impact = int(f_raw or 0) - (frame_offset or 0)
        if not (0 <= f_impact < len(pose_history)) and (0 <= int(f_raw or 0) < len(pose_history)):
            f_impact = int(f_raw or 0)
        rep: dict[str, Any] = {"rep": i_st + 1, "tempo_s": round(int(f_raw or 0) / fps_safe, 2)}
        if 0 <= f_impact < len(pose_history):
            lm_imp = pose_history[f_impact]
            if lm_imp and "RIGHT_WRIST" in lm_imp and "NOSE" in lm_imp:
                lat_dev = abs(lm_imp["RIGHT_WRIST"]["x"] - lm_imp["NOSE"]["x"])
                center_scores.append(max(0.0, 1.0 - (lat_dev * 5.0)))
                target_scores.append(max(0.0, 1.0 - (lat_dev * 3.5)))
                rep["centro"] = round(center_scores[-1] * 100.0, 1)
                rep["alvo"] = round(target_scores[-1] * 100.0, 1)
            if lm_imp and "LEFT_SHOULDER" in lm_imp and "LEFT_HIP" in lm_imp:
                tilt_imp = abs(lm_imp["LEFT_SHOULDER"]["x"] - lm_imp["LEFT_HIP"]["x"])
                rep["postura"] = round(max(0.0, 1.0 - (tilt_imp * 4.0)) * 100.0, 1)
            furi_vals = []
            for f_b in range(max(0, f_impact - furi_window), f_impact + 1):
                lm_b = pose_history[f_b]
                if lm_b and "RIGHT_WRIST" in lm_b and "NOSE" in lm_b:
                    furi_vals.append(max(0.0, 1.0 - (lm_b["RIGHT_WRIST"]["y"] - lm_b["NOSE"]["y"])))
            if furi_vals:
                rep["furikaburi"] = round(min(1.0, max(furi_vals)) * 100.0, 1)
            if uses_fumikomi:
                kkt = measure_kikentai(pose_history, f_impact, fps_safe)
                if kkt is not None:
                    rep["kikentai_ms"], rep["kikentai"] = kkt
                    kikentai_scores.append(kkt[1] / 100.0)
        rep_details.append(rep)

    if strikes:
        if not center_scores:
            center_scores = [0.80]
        if not target_scores:
            target_scores = [0.78]
    else:
        center_scores = [0.78]
        target_scores = [0.75]

    score_trajetoria = float(np.mean(target_scores)) * 100.0
    score_centro = float(np.mean(center_scores)) * 100.0
    prec_sub = {"trajetoria_alvo": round(score_trajetoria, 1), "controle_linha_centro": round(score_centro, 1)}

    kkt_min = max(2, int(np.ceil(KIKENTAI_MIN_MEASURED_FRACTION * len(strikes))))
    if uses_fumikomi and len(kikentai_scores) >= kkt_min:
        score_kikentai = float(np.mean(kikentai_scores)) * 100.0
        prec_sub["kikentai_sincronismo"] = round(score_kikentai, 1)
        precisao = (score_trajetoria * 0.40) + (score_kikentai * 0.35) + (score_centro * 0.25)
    else:
        precisao = (score_trajetoria * 0.40 + score_centro * 0.25) / 0.65
        if not uses_fumikomi:
            motivo = "não se aplica a esta modalidade (sem fumikomi)"
        elif not strikes:
            motivo = "nenhum golpe detectado"
        else:
            motivo = (f"o pé do fumikomi foi medido em {len(kikentai_scores)} de {len(strikes)} golpes "
                      f"(mínimo {kkt_min}): pés fora da imagem ou sem fumikomi visível")
        nao_medidos.append({"metrica": "kikentai_sincronismo", "label": "Sincronismo Ki-Ken-Tai-Ichi", "motivo": motivo})

    total_reps = len(strikes)
    if presence_duration_seconds is not None and presence_duration_seconds > 0:
        duration_min = max(0.1, presence_duration_seconds / 60.0)
    else:
        duration_min = max(0.1, (len(pose_history) / max(1.0, fps)) / 60.0)
    cadence_cpm = total_reps / duration_min

    if len(strikes) >= 3:
        intervals_frames = [abs(int(strikes[i].impact_frame or 0) - int(strikes[i - 1].impact_frame or 0))
                            for i in range(1, len(strikes))]
        intervals_sec = [f / fps for f in intervals_frames]
        std_dev_sec = float(np.std(intervals_sec))
        mean_int = float(np.mean(intervals_sec))
        cv = std_dev_sec / max(0.1, mean_int)
        ritmo = max(0.0, 1.0 - cv) * 100.0
    else:
        std_dev_sec = 0.45
        ritmo = 80.0

    half_pt = len(valid_poses) // 2
    if half_pt >= 15:
        # G6b: as metades são de ``posture_scores``, cortadas pelo número de poses válidas; sem
        # ombro e quadril esquerdos em parte das poses, uma metade fica vazia e a nota vira NaN.
        first = float(np.mean(posture_scores[:half_pt])) if posture_scores[:half_pt] else float("nan")
        second = float(np.mean(posture_scores[half_pt:])) if posture_scores[half_pt:] else float("nan")
        stamina_ratio = second / max(0.01, first)
        score_fadiga = float(np.clip(stamina_ratio * 100.0, 50.0, 100.0))
    else:
        score_fadiga = 85.0

    expected = MODALITIES[modality_key].expected_cadence_cpm if modality_key in MODALITIES else DEFAULT_CADENCE_RANGE
    if expected[0] <= cadence_cpm <= expected[1]:
        cadence_score = 95.0
    elif cadence_cpm < expected[0]:
        cadence_score = max(50.0, 95.0 - (expected[0] - cadence_cpm) * 3.0)
    else:
        cadence_score = max(60.0, 95.0 - (cadence_cpm - expected[1]) * 1.5)

    constancia = (ritmo * 0.45) + (score_fadiga * 0.35) + (cadence_score * 0.20)
    const_sub = {
        "regularidade_ritmo": round(ritmo, 1),
        "resistencia_fadiga": round(score_fadiga, 1),
        "adequacao_cadencia": round(cadence_score, 1),
    }
    return _pillar_dict(movimentacao, precisao, constancia, mov_sub, prec_sub, const_sub, cadence_cpm,
                        std_dev_sec, total_reps, rep_details, nao_medidos)


def _profile(k_id: str, pillars: dict[str, Any], strikes: Sequence[StrikeEvent], fps: float, presence_frames: int,
             presence_seconds: float, intervals: Sequence[Any], reentry_count: int = 0) -> dict[str, Any]:
    """Campos calculados de ``KendokaTrainingProfile.to_dict``."""
    return {
        "kendoka_id": k_id,
        "pillars": pillars,
        "repetition_timeline": repetition_timeline(strikes, fps),
        "presence_frames": presence_frames,
        "presence_seconds": round(float(presence_seconds), 1),
        "presence_intervals": list(intervals),
        "reentry_count": reentry_count,
    }


def _sorted_kenshis(histories: Mapping[str, History]) -> list[str]:
    return sorted(histories.keys(), key=lambda k: len([p for p in histories[k] if p]), reverse=True)


# --- Sessões e blocos ---------------------------------------------------------------------------

def auto_segments(
    primary: History,
    secondary: History | None,
    indexed_strikes: Sequence[tuple[int, float, str]],
    total_frames: int,
    fps: float,
    has_sonkyo: bool = False,
) -> list[dict[str, Any]]:
    """Caso C de ``segment_training_sequence``: janelas, suavização e fusão pela regra fixa."""
    fps_safe = max(1.0, float(fps or 30.0))
    total_duration_sec = max(1.0, total_frames / fps_safe)
    raw: list[dict[str, Any]] = []
    if total_duration_sec < 20.0:
        key, conf = detect_modality(primary, secondary, [t for _, _, t in indexed_strikes], fps_safe, has_sonkyo)
        return [{"start_frame": 0, "end_frame": total_frames, "start_seconds": 0.0,
                 "end_seconds": total_duration_sec, "start_timestamp": "00:00",
                 "end_timestamp": format_mmss(total_duration_sec), "modality_key": key, "confidence": conf,
                 "detection_method": AUTO_DETECTED}]

    if total_duration_sec <= 60.0:
        win_sec = 10.0
    elif total_duration_sec <= 360.0:
        win_sec = 15.0
    else:
        win_sec = 30.0
    win_frames = max(round(win_sec * fps_safe), 15)

    def strikes_in(a: int, b: int) -> list[str]:
        return [t for f_i, _, t in indexed_strikes if a <= f_i < b or (b == total_frames and f_i == total_frames)]

    windows: list[dict[str, Any]] = []
    cur_f = 0
    while cur_f < total_frames:
        nxt_f = min(total_frames, cur_f + win_frames)
        if (total_frames - nxt_f) < int(win_frames * 0.40):
            nxt_f = total_frames
        key, conf = detect_modality(
            primary[cur_f:nxt_f], secondary[cur_f:nxt_f] if secondary else None, strikes_in(cur_f, nxt_f),
            fps_safe, has_sonkyo and (cur_f == 0 or nxt_f == total_frames),
        )
        windows.append({"start_frame": cur_f, "end_frame": nxt_f, "start_seconds": cur_f / fps_safe,
                        "end_seconds": nxt_f / fps_safe, "modality_key": key, "confidence": conf})
        cur_f = nxt_f

    if len(windows) >= 3:
        for i in range(1, len(windows) - 1):
            prev_mod, next_mod = windows[i - 1]["modality_key"], windows[i + 1]["modality_key"]
            if prev_mod == next_mod and windows[i]["modality_key"] != prev_mod:
                windows[i]["modality_key"] = prev_mod

    merged: list[dict[str, Any]] = []
    for w in windows:
        if not merged or merged[-1]["modality_key"] != w["modality_key"]:
            merged.append(dict(w))
        else:
            merged[-1]["end_frame"] = w["end_frame"]
            merged[-1]["end_seconds"] = w["end_seconds"]

    for mw in merged:
        sf, ef = mw["start_frame"], mw["end_frame"]
        key, conf = detect_modality(
            primary[sf:ef], secondary[sf:ef] if secondary else None, strikes_in(sf, ef), fps_safe,
            has_sonkyo and (sf == 0 or ef == total_frames),
        )
        raw.append({"start_frame": sf, "end_frame": ef, "start_seconds": sf / fps_safe,
                    "end_seconds": ef / fps_safe, "start_timestamp": format_mmss(sf / fps_safe),
                    "end_timestamp": format_mmss(ef / fps_safe), "modality_key": key, "confidence": conf,
                    "detection_method": AUTO_DETECTED})

    compact: list[dict[str, Any]] = []
    for seg in raw:
        if not compact or compact[-1]["modality_key"] != seg["modality_key"]:
            compact.append(seg)
        else:
            compact[-1]["end_frame"] = seg["end_frame"]
            compact[-1]["end_seconds"] = seg["end_seconds"]
            compact[-1]["end_timestamp"] = seg["end_timestamp"]
            compact[-1]["confidence"] = round((compact[-1]["confidence"] + seg["confidence"]) / 2.0, 2)
    return compact


def _indexed(strikes_map: Mapping[str, Sequence[StrikeEvent]], fps: float) -> tuple[dict[str, list[tuple[int, float, StrikeEvent]]], list[tuple[int, float, StrikeEvent]]]:
    by_k: dict[str, list[tuple[int, float, StrikeEvent]]] = {}
    flat: list[tuple[int, float, StrikeEvent]] = []
    for k_id, s_list in strikes_map.items():
        rows = [(*strike_frame_and_sec(s, fps), s) for s in s_list]
        by_k[k_id] = rows
        flat.extend(rows)
    return by_k, flat


def segment_sequence(
    histories: Mapping[str, History],
    strikes_map: Mapping[str, Sequence[StrikeEvent]],
    fps: float,
    modality_override: str | None = None,
    segments_override: Sequence[Mapping[str, Any]] | None = None,
    has_sonkyo: bool = False,
) -> list[dict[str, Any]]:
    """``segment_training_sequence`` (casos A, B e C) e a avaliação de cada praticante por sessão."""
    fps_safe = max(1.0, float(fps or 30.0))
    total_frames = max(1, max([len(h) for h in histories.values()]) if histories else 1)
    total_duration_sec = max(1.0, total_frames / fps_safe)
    sorted_k = _sorted_kenshis(histories)
    primary = histories.get(sorted_k[0], []) if sorted_k else []
    secondary = histories.get(sorted_k[1], []) if len(sorted_k) > 1 else None
    by_k, flat = _indexed(strikes_map, fps_safe)

    raw: list[dict[str, Any]] = []
    if segments_override:
        for spec in segments_override:
            if not isinstance(spec, Mapping):
                continue
            if "start_seconds" in spec and spec["start_seconds"] is not None:
                s_sec = float(spec["start_seconds"])
            else:
                s_sec = parse_mmss(spec.get("start_timestamp", spec.get("start_time", spec.get("start", "00:00"))), 0.0)
            if "end_seconds" in spec and spec["end_seconds"] is not None:
                e_sec = float(spec["end_seconds"])
            else:
                e_sec = parse_mmss(
                    spec.get("end_timestamp", spec.get("end_time", spec.get("end", format_mmss(total_duration_sec)))),
                    total_duration_sec,
                )
            if e_sec <= s_sec:
                e_sec = max(s_sec + 1.0, total_duration_sec)
            s_frame = max(0, round(s_sec * fps_safe))
            e_frame = max(s_frame + 1, round(e_sec * fps_safe))
            req = str(spec.get("modality_key", "auto") or "auto").strip()
            if req in MODALITIES:
                key = req
                method = str(spec.get("detection_method") or MANUAL_SELECT)
                conf = float(spec.get("detection_confidence", 1.0)) if method == MODEL_METHOD else 1.0
            else:
                p_slice = primary[min(s_frame, len(primary)):min(e_frame, len(primary))]
                s_slice = secondary[min(s_frame, len(secondary)):min(e_frame, len(secondary))] if secondary else None
                seg_types = [st.type for _, sc, st in flat
                             if s_sec <= sc < e_sec or (s_sec == 0 and sc == 0)
                             or (abs(e_sec - total_duration_sec) < 0.5 and sc <= e_sec)]
                key, conf = detect_modality(p_slice if p_slice else primary, s_slice if s_slice else secondary,
                                            seg_types, fps_safe, has_sonkyo)
                method = AUTO_DETECTED
            raw.append({"start_frame": s_frame, "end_frame": e_frame, "start_seconds": s_sec, "end_seconds": e_sec,
                        "start_timestamp": spec.get("start_timestamp") or format_mmss(s_sec),
                        "end_timestamp": spec.get("end_timestamp") or format_mmss(e_sec),
                        "modality_key": key, "confidence": conf, "detection_method": method})
    elif modality_override and modality_override in MODALITIES:
        raw.append({"start_frame": 0, "end_frame": total_frames, "start_seconds": 0.0,
                    "end_seconds": total_duration_sec, "start_timestamp": "00:00",
                    "end_timestamp": format_mmss(total_duration_sec), "modality_key": modality_override,
                    "confidence": 1.0, "detection_method": MANUAL_SELECT})
    else:
        raw = auto_segments(primary, secondary, [(f, sc, st.type) for f, sc, st in flat], total_frames, fps_safe,
                            has_sonkyo)

    out: list[dict[str, Any]] = []
    for idx_seg, seg in enumerate(raw, start=1):
        sf, ef = int(seg["start_frame"]), int(seg["end_frame"])
        s_sec, e_sec = float(seg["start_seconds"]), float(seg["end_seconds"])
        seg_dur = max(0.1, e_sec - s_sec)
        mod_k = seg["modality_key"]
        kendokas = []
        total_reps = 0
        for k_id in sorted_k:
            full = histories.get(k_id, [])
            if sf < len(full):
                k_slice: list[Pose] = list(full[sf:min(ef, len(full))])
            else:
                k_slice = [p for p in full if p][:max(1, round(seg_dur * fps_safe))]  # type: ignore[assignment]
            valid = [p for p in k_slice if p]
            k_strikes = [st for _, sc, st in by_k.get(k_id, [])
                         if s_sec <= sc < e_sec or (idx_seg == len(raw) and abs(sc - e_sec) <= 0.5)]
            total_reps += len(k_strikes)
            if valid:
                pres = max(0.1, min(seg_dur, len(valid) / fps_safe))
                if len(k_slice) > 0 and (len(valid) / len(k_slice)) >= 0.70:
                    pres = seg_dur
            else:
                pres = seg_dur
            # G8: praticante ausente na sessão é avaliado com as poses do vídeo inteiro.
            pillars = pillar_metrics(k_slice if valid else full, k_strikes, mod_k, fps_safe, pres, frame_offset=sf)
            kendokas.append(_profile(k_id, pillars, k_strikes, fps_safe, len(valid), pres, [(sf, ef)]))
        start_seconds, end_seconds = round(s_sec, 2), round(e_sec, 2)
        out.append({
            "segment_index": idx_seg,
            "start_frame": sf,
            "end_frame": ef,
            "start_seconds": start_seconds,
            "end_seconds": end_seconds,
            "start_timestamp": seg.get("start_timestamp") or format_mmss(s_sec),
            "end_timestamp": seg.get("end_timestamp") or format_mmss(e_sec),
            "duration_seconds": round(max(0.1, end_seconds - start_seconds), 2),
            "modality_key": mod_k,
            "detection_confidence": round(float(seg["confidence"]), 2),
            "detection_method": seg["detection_method"],
            "total_repetitions": total_reps,
            "kendokas": kendokas,
        })
    return out


def modality_blocks(
    sub_sessions: Sequence[Mapping[str, Any]],
    histories: Mapping[str, History],
    strikes_map: Mapping[str, Sequence[StrikeEvent]],
    fps: float,
) -> list[dict[str, Any]]:
    """``build_modality_blocks``: sessões agrupadas por modalidade, praticante a praticante."""
    if not sub_sessions:
        return []
    fps_safe = max(1.0, float(fps or 30.0))
    sorted_k = _sorted_kenshis(histories)
    by_k, _ = _indexed(strikes_map, fps_safe)
    grouped: dict[str, list[Mapping[str, Any]]] = {}
    for ss in sub_sessions:
        grouped.setdefault(ss["modality_key"], []).append(ss)

    blocks = []
    for b_idx, (mod_k, ss_list) in enumerate(grouped.items(), start=1):
        intervals = [{key: ss[key] for key in ("segment_index", "start_frame", "end_frame", "start_seconds",
                                               "end_seconds", "start_timestamp", "end_timestamp",
                                               "duration_seconds", "total_repetitions")} for ss in ss_list]
        total_dur = sum(ss["duration_seconds"] for ss in ss_list)
        total_reps = sum(ss["total_repetitions"] for ss in ss_list)
        methods = [ss["detection_method"] for ss in ss_list]
        avg_conf = round(float(np.mean([ss["detection_confidence"] for ss in ss_list])), 2)
        method = next((m for m in (MANUAL_SELECT, MODEL_METHOD) if m in methods), AUTO_DETECTED)

        kendokas = []
        for k_id in sorted_k:
            full = histories.get(k_id, [])
            concat: list[Pose] = []
            k_strikes: list[StrikeEvent] = []
            frames_iv: list[tuple[int, int]] = []
            pres = 0.0
            for ss in ss_list:
                sf, ef = ss["start_frame"], ss["end_frame"]
                if sf < len(full):
                    sl: list[Pose] = list(full[sf:min(ef, len(full))])
                else:
                    sl = [p for p in full if p][:max(1, round(ss["duration_seconds"] * fps_safe))]  # type: ignore[assignment]
                concat.extend(sl)
                frames_iv.append((sf, ef))
                valid_sl = [p for p in sl if p]
                if valid_sl and len(sl) > 0 and (len(valid_sl) / len(sl)) >= 0.70:
                    pres += ss["duration_seconds"]
                elif valid_sl:
                    pres += min(ss["duration_seconds"], len(valid_sl) / fps_safe)
                else:
                    pres += ss["duration_seconds"]
                for _, sc, st in by_k.get(k_id, []):
                    if ss["start_seconds"] <= sc < ss["end_seconds"] or (
                            ss["segment_index"] == len(sub_sessions) and abs(sc - ss["end_seconds"]) <= 0.5):
                        k_strikes.append(st)
            pres = max(0.1, pres)
            # G9: as poses concatenadas são lidas pelo frame do vídeo inteiro (sem deslocamento).
            pillars = pillar_metrics(concat if [p for p in concat if p] else full, k_strikes, mod_k, fps_safe, pres)
            kendokas.append(_profile(k_id, pillars, k_strikes, fps_safe, len([p for p in concat if p]), pres,
                                     frames_iv))
        blocks.append({
            "block_index": b_idx,
            "modality_key": mod_k,
            "intervals": intervals,
            "session_count": len(intervals),
            "total_duration_seconds": round(float(total_dur), 2),
            "total_repetitions": total_reps,
            "detection_confidence": avg_conf,
            "detection_method": method,
            "kendokas": kendokas,
        })
    return blocks


# --- Sessão inteira -----------------------------------------------------------------------------

def _feedback(pillars: Mapping[str, Any], modality_key: str | None,
              catalog: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """``generate_pedagogical_feedback``: as três listas do perfil e o diagnóstico completo."""
    diag = build_diagnosis(pillars, modality_key, modality_meta(modality_key), catalog)
    strengths, improvements, exercises = legacy_lists(diag)
    return {"strengths": strengths, "improvements": improvements, "recommended_exercises": exercises,
            "diagnosis": diag}


def analyze_session_legacy(
    histories: Mapping[str, History],
    strikes_map: Mapping[str, Sequence[StrikeEvent]],
    fps: float,
    modality_override: str | None = None,
    segments_override: Sequence[Mapping[str, Any]] | None = None,
    kenshis_metadata: Sequence[Mapping[str, Any]] | None = None,
    catalog: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """``analyze_multi_session`` sem classificador treinado (``model_prediction=None``).

    ``catalog``: exercícios do diagnóstico; padrão: o catálogo do pacote (cópia do legado).
    """
    exercises = load_catalog().exercises if catalog is None else catalog
    meta_by_id = {m.get("kenshi_id"): m for m in (kenshis_metadata or [])}
    total_frames = max([len(h) for h in histories.values()]) if histories else 1
    duration_sec = max(1.0, total_frames / max(1.0, fps))
    sorted_k = _sorted_kenshis(histories)
    primary = histories.get(sorted_k[0], []) if sorted_k else []
    secondary = histories.get(sorted_k[1], []) if len(sorted_k) > 1 else None

    if modality_override and modality_override in MODALITIES:
        modality_key, confidence, method, is_override = modality_override, 1.0, MANUAL_SELECT, True
    else:
        all_types = [s.type for s_list in strikes_map.values() for s in s_list]
        modality_key, confidence = detect_modality(primary, secondary, all_types, fps, has_sonkyo=False)
        method, is_override = AUTO_DETECTED, False

    kendokas = []
    for k_id in sorted_k:
        hist = histories[k_id]
        meta = meta_by_id.get(k_id, {})
        presence_frames = meta.get("presence_frames", len([p for p in hist if p]))
        presence_sec = max(0.1, presence_frames / max(1.0, fps))
        k_strikes = strikes_map.get(k_id, [])
        pillars = pillar_metrics(hist, k_strikes, modality_key, fps, presence_sec)
        kendokas.append({**_profile(k_id, pillars, k_strikes, fps, presence_frames, presence_sec,
                                    meta.get("presence_intervals", []), meta.get("reentry_count", 0)),
                         **_feedback(pillars, modality_key, exercises)})

    sub_sessions = segment_sequence(histories, strikes_map, fps, modality_override, segments_override, has_sonkyo=False)
    blocks = modality_blocks(sub_sessions, histories, strikes_map, fps)
    for container in (*sub_sessions, *blocks):
        for kendoka in container["kendokas"]:
            kendoka.update(_feedback(kendoka["pillars"], container["modality_key"], exercises))
    if blocks and not is_override:
        modality_key = max(blocks, key=lambda b: b["total_duration_seconds"])["modality_key"]

    return {
        "modality_key": modality_key,
        "detection_confidence": round(float(confidence), 2),
        "detection_method": method,
        "is_manual_override": is_override,
        "duration_seconds": round(float(duration_sec), 2),
        "total_frames_analyzed": total_frames,
        "kendokas": kendokas,
        "sub_sessions": sub_sessions,
        "modality_blocks": blocks,
    }


def analyze_training_legacy(
    histories: Mapping[str, History],
    fps: float,
    modality_override: str | None = None,
    segments_override: Sequence[Mapping[str, Any]] | None = None,
    kenshis_metadata: Sequence[Mapping[str, Any]] | None = None,
    spotter: EventSpotter | None = None,
    catalog: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Golpes de cada praticante e análise da sessão, como em ``_finish_training_analysis``.

    Devolve a análise e os golpes, em ordem de impacto (``repetitions``).
    """
    spotter = spotter or EventSpotter()
    strikes_by: dict[str, list[StrikeEvent]] = {}
    for k_id, hist in histories.items():
        if len([p for p in hist if p]) < MIN_VALID_POSES:
            continue
        strikes_by[k_id] = spotter.detect_strikes(list(hist), fps=fps,  # type: ignore[arg-type]  # só leitura
                                                  attacker_id=k_id, attacker_name=k_id,
                                                  filter_out_of_bounds=False)
    analysis = analyze_session_legacy(histories, strikes_by, fps, modality_override, segments_override,
                                      kenshis_metadata, catalog)
    repetitions = sorted((s for s_list in strikes_by.values() for s in s_list), key=lambda s: s.impact_frame)
    return {**analysis, "repetitions": repetitions}
