"""Detecção do Sonkyō e dos limites da luta, idêntica ao legado.

Cópia de ``legacy/streamlit/src/analytics/sonkyo_detector.py``, verificada por teste
diferencial com tolerância 0. Diferenças, nenhuma delas no resultado:

- **Sem disco:** o perfil aprendido entra como parâmetro (``learned_profile``) e fica em
  memória (``self.learned_profile``). O legado lê e grava ``config/sonkyo_learned_profile.json``
  durante a análise; quem quiser persistir o perfil grava ``learned_profile`` por conta própria.
- **Sem log:** o legado registra o aprendizado com ``log_event``.
- **Perfil próprio por detector (K9):** no legado, o aprendizado acrescenta exemplares à lista
  do perfil padrão do módulo, e todo detector criado depois começa com eles. Aqui cada detector
  recebe uma cópia profunda. Os exemplares não afetam a detecção.

Achados preservados neste modo (veja ``sonkyo.measured`` para as regras aprovadas):

- **K1:** sem Sonkyō detectado, inventa um no início e no fim do vídeo e devolve
  ``has_initial_sonkyo``/``has_final_sonkyo`` verdadeiros mesmo assim.
- **K2:** nesse caso, descarta ~1,5 s no começo e no fim do vídeo.
- **K3:** em vídeo curto sem Sonkyō, o fim da luta pode cair depois do último frame.
- **K4:** a correção manual altera os limiares de todos os vídeos seguintes.
- **K5:** os limiares aprendidos de quadril e de joelho não são usados na avaliação.
- **K6:** sem pernas, o ângulo do joelho é estimado pelo quadril; sem nariz, a cabeça fica 0,14
  acima do ombro; sem pés, o ponto mais baixo do corpo substitui o pé.
- **K7:** janelas em frames de 30 fps.
- **K8:** o fim de um intervalo ora é o primeiro frame depois do Sonkyō, ora o último dele; a
  suavização preenche as pontas com zero.
"""

from __future__ import annotations

import copy
import time
from typing import Any, cast

import numpy as np

DEFAULT_SONKYO_LEARNED_PROFILE: dict[str, Any] = {
    "samples_count": 0,
    "learned_rel_height_threshold": 0.82,
    "learned_hip_drop_threshold": 0.08,
    "learned_hip_ratio_threshold": 0.48,
    "learned_knee_angle_threshold": 120.0,
    "learned_torso_ratio": 0.60,
    "learned_min_duration_frames": 6,
    "exemplars": [],
    "last_updated_at": None,
}


class SonkyoInterval:
    def __init__(self, start_frame: int, end_frame: int, fps: float, interval_type: str = "INITIAL",
                 confidence: float = 0.85, is_detected: bool = True):
        self.start_frame = start_frame
        self.end_frame = end_frame
        self.fps = fps
        self.interval_type = interval_type  # "INITIAL", "FINAL" ou "INTERMEDIATE"
        self.confidence = confidence
        self.is_detected = is_detected

    @property
    def duration_seconds(self) -> float:
        return max(0.0, (self.end_frame - self.start_frame) / self.fps)

    def to_dict(self) -> dict[str, Any]:
        return {
            "interval_type": self.interval_type,
            "start_frame": self.start_frame,
            "end_frame": self.end_frame,
            "duration_seconds": round(self.duration_seconds, 2),
            "confidence": round(self.confidence, 3),
            "is_detected": self.is_detected,
            "start_timestamp": self.frame_to_timestamp(self.start_frame, self.fps),
            "end_timestamp": self.frame_to_timestamp(self.end_frame, self.fps),
        }

    @staticmethod
    def frame_to_timestamp(frame: int, fps: float) -> str:
        seconds = max(0.0, frame / fps)
        mins = int(seconds // 60)
        secs = int(seconds % 60)
        millis = int((seconds - int(seconds)) * 1000)
        return f"{mins:02d}:{secs:02d}.{millis:03d}"

    @staticmethod
    def timestamp_to_frame(timestamp_str: str, fps: float) -> int:
        """Converte 'MM:SS.mmm', 'SS.mmm' ou 'SS' em frame; texto inválido vira 0, como no legado."""
        if not timestamp_str:
            return 0
        try:
            ts = str(timestamp_str).strip().lower().replace("s", "")
            if ":" in ts:
                parts = ts.split(":")
                mins = float(parts[0])
                secs = float(parts[1])
                total_sec = mins * 60.0 + secs
            else:
                total_sec = float(ts)
            return max(0, int(round(total_sec * fps)))
        except Exception:  # noqa: BLE001 - fidelidade ao legado: qualquer falha vira frame 0
            return 0


def _height_and_hip(p: dict[str, Any]) -> tuple[float | None, float | None]:
    all_ys = [pt["y"] for pt in p.values() if isinstance(pt, dict) and "y" in pt]
    height = (max(all_ys) - min(all_ys)) if all_ys else None
    hip = None
    if "RIGHT_HIP" in p or "LEFT_HIP" in p:
        hip = float(np.mean([p[k]["y"] for k in ["RIGHT_HIP", "LEFT_HIP"] if k in p]))
    return height, hip


def _standing_baseline(history: list[dict[str, Any] | None]) -> tuple[float, float]:
    valid_heights = []
    valid_hip_ys = []
    for p in history:
        if p:
            height, hip = _height_and_hip(p)
            if height is not None:
                valid_heights.append(height)
            if hip is not None:
                valid_hip_ys.append(hip)
    standing_height = float(np.percentile(valid_heights, 85)) if len(valid_heights) >= 5 else 0.60
    standing_hip_y = float(np.percentile(valid_hip_ys, 15)) if len(valid_hip_ys) >= 5 else 0.58
    return standing_height, standing_hip_y


class SonkyoDetector:
    def __init__(
        self,
        min_sonkyo_duration_frames: int = 6,
        hip_drop_ratio_threshold: float = 0.48,
        knee_angle_max_threshold: float = 120.0,
        spine_tilt_max_threshold: float = 40.0,
        learned_profile: dict[str, Any] | None = None,
    ):
        self.min_sonkyo_duration_frames = min_sonkyo_duration_frames
        self.hip_drop_ratio_threshold = hip_drop_ratio_threshold
        self.knee_angle_max_threshold = knee_angle_max_threshold
        self.spine_tilt_max_threshold = spine_tilt_max_threshold

        self.learned_profile: dict[str, Any] = copy.deepcopy(DEFAULT_SONKYO_LEARNED_PROFILE)
        if learned_profile:
            self.learned_profile.update(copy.deepcopy(learned_profile))
        self._apply_learned_profile()

    def _apply_learned_profile(self) -> None:
        if self.learned_profile.get("samples_count", 0) > 0:
            self.hip_drop_ratio_threshold = self.learned_profile.get("learned_hip_ratio_threshold", self.hip_drop_ratio_threshold)
            self.knee_angle_max_threshold = self.learned_profile.get("learned_knee_angle_threshold", self.knee_angle_max_threshold)
            self.min_sonkyo_duration_frames = self.learned_profile.get("learned_min_duration_frames", self.min_sonkyo_duration_frames)

    def get_learned_stats(self) -> dict[str, Any]:
        return {
            "samples_count": self.learned_profile.get("samples_count", 0),
            "learned_rel_height_threshold": self.learned_profile.get("learned_rel_height_threshold", 0.82),
            "learned_hip_drop_threshold": self.learned_profile.get("learned_hip_drop_threshold", 0.08),
            "learned_hip_ratio_threshold": self.learned_profile.get("learned_hip_ratio_threshold", 0.48),
            "learned_knee_angle_threshold": self.learned_profile.get("learned_knee_angle_threshold", 120.0),
            "exemplars_count": len(self.learned_profile.get("exemplars", [])),
            "last_updated_at": self.learned_profile.get("last_updated_at", "Nenhum aprendizado registrado"),
        }

    def reset_learned_profile(self) -> None:
        self.learned_profile = copy.deepcopy(DEFAULT_SONKYO_LEARNED_PROFILE)
        self.hip_drop_ratio_threshold = 0.48
        self.knee_angle_max_threshold = 120.0
        self.min_sonkyo_duration_frames = 6

    def learn_from_annotation(
        self,
        pose_history: list[dict[str, Any] | None],
        start_frame: int,
        end_frame: int,
        fps: float = 30.0,
        interval_type: str = "INITIAL",
    ) -> dict[str, Any]:
        """Atualiza ``self.learned_profile`` com as medidas do intervalo anotado (sem gravar)."""
        if not pose_history:
            return {"status": "warning", "message": "Histórico de poses vazio para aprendizado."}

        start_f = max(0, min(len(pose_history) - 1, start_frame))
        end_f = max(start_f, min(len(pose_history) - 1, end_frame))

        annotated_poses = cast("list[dict[str, Any]]", [pose_history[i] for i in range(start_f, end_f + 1) if i < len(pose_history) and pose_history[i]])
        if not annotated_poses:
            return {
                "status": "warning",
                "message": "Nenhuma pose válida encontrada no intervalo fornecido para aprendizado.",
                "samples_count": self.learned_profile.get("samples_count", 0),
            }

        standing_height, standing_hip_y = _standing_baseline(pose_history)

        observed_hip_ratios = []
        observed_torso_ratios = []
        observed_knee_angles = []
        observed_spine_tilts = []
        observed_rel_heights = []
        observed_hip_drops = []

        for p in annotated_poses:
            _, _, m = self.evaluate_sonkyo_pose(p)
            observed_hip_ratios.append(m["hip_ratio"])
            observed_torso_ratios.append(m["torso_ratio"])
            observed_knee_angles.append(m["knee_angle"])
            observed_spine_tilts.append(m["spine_tilt"])

            height, _hip = _height_and_hip(p)
            if height is not None and standing_height > 0.05:
                observed_rel_heights.append(height / standing_height)
            hip_ys = [p[k]["y"] for k in ["RIGHT_HIP", "LEFT_HIP"] if k in p]
            if hip_ys and standing_hip_y > 0.05:
                observed_hip_drops.append(float(np.mean(hip_ys)) - standing_hip_y)

        # Toda pose anotada não vazia produz as quatro medidas acima (evaluate_sonkyo_pose devolve
        # valores padrão quando faltam pontos); só as duas últimas listas podem ficar vazias.
        mean_hip_ratio = float(np.mean(observed_hip_ratios))
        mean_torso_ratio = float(np.mean(observed_torso_ratios))
        mean_knee_angle = float(np.mean(observed_knee_angles))
        mean_spine_tilt = float(np.mean(observed_spine_tilts))
        mean_rel_height = float(np.mean(observed_rel_heights)) if observed_rel_heights else 0.70
        mean_hip_drop = float(np.mean(observed_hip_drops)) if observed_hip_drops else 0.12

        duration_frames = end_f - start_f + 1

        samples = self.learned_profile.get("samples_count", 0)
        alpha = 0.35 if samples > 0 else 0.80

        curr_rel_h = self.learned_profile.get("learned_rel_height_threshold", 0.82)
        curr_hip_drop = self.learned_profile.get("learned_hip_drop_threshold", 0.08)
        curr_hip_r = self.learned_profile.get("learned_hip_ratio_threshold", self.hip_drop_ratio_threshold)
        curr_knee = self.learned_profile.get("learned_knee_angle_threshold", self.knee_angle_max_threshold)

        new_rel_h = float((1 - alpha) * curr_rel_h + alpha * (mean_rel_height + 0.06))
        new_hip_drop = float((1 - alpha) * curr_hip_drop + alpha * max(0.04, mean_hip_drop - 0.02))
        new_hip_r = float((1 - alpha) * curr_hip_r + alpha * (mean_hip_ratio + 0.04))
        new_knee = float((1 - alpha) * curr_knee + alpha * min(150.0, mean_knee_angle + 10.0))

        self.learned_profile["learned_rel_height_threshold"] = round(new_rel_h, 3)
        self.learned_profile["learned_hip_drop_threshold"] = round(new_hip_drop, 3)
        self.learned_profile["learned_hip_ratio_threshold"] = round(new_hip_r, 3)
        self.learned_profile["learned_knee_angle_threshold"] = round(new_knee, 1)
        self.learned_profile["learned_torso_ratio"] = round(float(mean_torso_ratio), 3)
        self.learned_profile["samples_count"] = samples + 1
        self.learned_profile["last_updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")

        exemplars = list(self.learned_profile.get("exemplars", []))
        exemplars.append({
            "interval_type": interval_type,
            "duration_frames": duration_frames,
            "mean_hip_ratio": round(mean_hip_ratio, 3),
            "mean_rel_height": round(mean_rel_height, 3),
            "mean_knee_angle": round(mean_knee_angle, 1),
            "mean_spine_tilt": round(mean_spine_tilt, 1),
        })
        if len(exemplars) > 50:
            exemplars = exemplars[-50:]
        self.learned_profile["exemplars"] = exemplars

        self._apply_learned_profile()

        return {
            "status": "success",
            "message": f"Padrão de Sonkyō aprendido com sucesso (Amostra #{samples+1}).",
            "samples_count": self.learned_profile["samples_count"],
            "learned_rel_height": new_rel_h,
            "learned_hip_ratio": new_hip_r,
            "learned_hip_drop": new_hip_drop,
        }

    @staticmethod
    def calculate_angle_2d(p1: np.ndarray, p2: np.ndarray, p3: np.ndarray) -> float:
        v1 = p1 - p2
        v2 = p3 - p2
        norm1 = np.linalg.norm(v1)
        norm2 = np.linalg.norm(v2)
        if norm1 == 0 or norm2 == 0:
            return 180.0
        cosine_angle = np.dot(v1, v2) / (norm1 * norm2)
        cosine_angle = np.clip(cosine_angle, -1.0, 1.0)
        return float(np.degrees(np.arccos(cosine_angle)))

    def evaluate_sonkyo_pose(self, landmarks: dict[str, Any] | None) -> tuple[bool, float, dict[str, float]]:
        """Devolve (é Sonkyō, confiança 0-1, medidas intermediárias)."""
        default = {"hip_ratio": 1.0, "torso_ratio": 0.35, "knee_angle": 180.0, "spine_tilt": 0.0}
        if not landmarks:
            return False, 0.0, dict(default)

        has_hips = "RIGHT_HIP" in landmarks or "LEFT_HIP" in landmarks
        has_shoulders = "RIGHT_SHOULDER" in landmarks or "LEFT_SHOULDER" in landmarks
        if not (has_hips and has_shoulders):
            return False, 0.0, dict(default)

        hip_y = float(np.mean([landmarks[k]["y"] for k in ["RIGHT_HIP", "LEFT_HIP"] if k in landmarks]))
        hip_x = float(np.mean([landmarks[k]["x"] for k in ["RIGHT_HIP", "LEFT_HIP"] if k in landmarks]))
        shoulder_y = float(np.mean([landmarks[k]["y"] for k in ["RIGHT_SHOULDER", "LEFT_SHOULDER"] if k in landmarks]))
        shoulder_x = float(np.mean([landmarks[k]["x"] for k in ["RIGHT_SHOULDER", "LEFT_SHOULDER"] if k in landmarks]))

        ankle_ys = [landmarks[k]["y"] for k in ["RIGHT_ANKLE", "LEFT_ANKLE", "RIGHT_FOOT_INDEX", "LEFT_FOOT_INDEX", "RIGHT_HEEL", "LEFT_HEEL"] if k in landmarks]
        if ankle_ys:
            ankle_y = float(max(ankle_ys))
        else:
            # Sempre há quadril e ombro aqui, então a lista nunca é vazia: o "hip_y + 0.30" do
            # legado (ramo da expressão condicional) é inalcançável.
            all_ys = [pt["y"] for pt in landmarks.values() if isinstance(pt, dict) and "y" in pt]
            ankle_y = float(max(all_ys))

        top_y = landmarks["NOSE"]["y"] if "NOSE" in landmarks else max(0.0, shoulder_y - 0.14)

        total_height = max(0.08, ankle_y - top_y)
        hip_to_ankle = max(0.0, ankle_y - hip_y)
        hip_ratio = hip_to_ankle / total_height

        torso_height = max(0.04, hip_y - shoulder_y)
        torso_ratio = torso_height / max(0.08, ankle_y - shoulder_y)

        knee_angle = 180.0
        side = next((s for s in ("RIGHT", "LEFT")
                     if f"{s}_HIP" in landmarks and f"{s}_KNEE" in landmarks and f"{s}_ANKLE" in landmarks), None)
        if side is not None:
            pts = [np.array([landmarks[f"{side}_{j}"]["x"], landmarks[f"{side}_{j}"]["y"]]) for j in ("HIP", "KNEE", "ANKLE")]
            knee_angle = self.calculate_angle_2d(*pts)
        elif hip_ratio < 0.42:
            knee_angle = 60.0 + (hip_ratio / 0.42) * 45.0
        else:
            knee_angle = 150.0

        spine_vec = np.array([shoulder_x - hip_x, shoulder_y - hip_y])
        norm_spine = np.linalg.norm(spine_vec)
        if norm_spine > 0:
            cos_tilt = np.dot(spine_vec, np.array([0.0, -1.0])) / norm_spine
            spine_tilt = float(np.degrees(np.arccos(np.clip(cos_tilt, -1.0, 1.0))))
        else:
            spine_tilt = 0.0

        score_hip = float(np.clip((0.36 - hip_ratio) / 0.16, 0.0, 1.0))
        score_torso = float(np.clip((torso_ratio - 0.50) / 0.20, 0.0, 1.0))
        score_knee = float(np.clip((130.0 - knee_angle) / 50.0, 0.0, 1.0))
        score_spine = float(np.clip(1.0 - (spine_tilt / self.spine_tilt_max_threshold), 0.0, 1.0))

        confidence = (0.35 * score_hip) + (0.35 * score_torso) + (0.20 * score_knee) + (0.10 * score_spine)
        is_sonkyo = (confidence >= 0.48) and (score_hip > 0.05 or score_torso > 0.05) and (knee_angle <= 140.0)

        metrics = {
            "hip_ratio": round(float(hip_ratio), 3),
            "torso_ratio": round(float(torso_ratio), 3),
            "knee_angle": round(float(knee_angle), 1),
            "spine_tilt": round(float(spine_tilt), 1),
            "confidence": round(float(confidence), 3),
        }
        return is_sonkyo, float(confidence), metrics

    def frame_probabilities(self, history: list[dict[str, Any] | None], total_frames: int) -> np.ndarray:
        """Nota de Sonkyō por frame de um lutador (``compute_combatant_sonkyo_probs`` no legado)."""
        learned_rel_h = self.learned_profile.get("learned_rel_height_threshold", 0.82)
        learned_hip_drop = self.learned_profile.get("learned_hip_drop_threshold", 0.08)
        probs = np.zeros(total_frames, dtype=np.float32)
        standing_height, standing_hip_y = _standing_baseline(history)

        for f_i in range(total_frames):
            p = history[f_i] if f_i < len(history) else None
            if not p:
                continue
            is_s, conf_pose, _ = self.evaluate_sonkyo_pose(p)

            height, _ = _height_and_hip(p)
            if height is not None and standing_height > 0.05:
                rel_height_score = float(np.clip((learned_rel_h - height / standing_height) / 0.22, 0.0, 1.0))
            else:
                rel_height_score = 0.0

            hip_ys = [p[k]["y"] for k in ["RIGHT_HIP", "LEFT_HIP"] if k in p]
            if hip_ys and standing_hip_y > 0.05:
                hip_drop_delta = float(np.mean(hip_ys)) - standing_hip_y
                hip_drop_score = float(np.clip(hip_drop_delta / max(0.04, learned_hip_drop * 1.5), 0.0, 1.0))
            else:
                hip_drop_score = 0.0

            combined_score = max(conf_pose, 0.50 * rel_height_score + 0.50 * hip_drop_score)
            if is_s:
                combined_score = max(combined_score, 0.75)
            probs[f_i] = combined_score
        return probs

    def detect_match_boundaries(
        self,
        pose_history: list[dict[str, Any] | None],
        fps: float = 30.0,
        secondary_pose_history: list[dict[str, Any] | None] | None = None,
        initial_sonkyo_override: dict[str, Any] | None = None,
        final_sonkyo_override: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Limites da luta. As correções manuais (overrides) atualizam ``self.learned_profile``."""
        total_frames = len(pose_history)
        if total_frames < self.min_sonkyo_duration_frames:
            half = max(1, total_frames // 2)
            init_s = SonkyoInterval(0, half, fps, interval_type="INITIAL", confidence=0.50, is_detected=False)
            fin_s = SonkyoInterval(half, max(half, total_frames - 1), fps, interval_type="FINAL", confidence=0.50, is_detected=False)
            return {
                "is_bounded": True,
                "has_initial_sonkyo": True,
                "has_final_sonkyo": True,
                "match_start_frame": half,
                "match_end_frame": max(half, total_frames - 1),
                "match_start_timestamp": SonkyoInterval.frame_to_timestamp(half, fps),
                "match_end_timestamp": SonkyoInterval.frame_to_timestamp(max(0, total_frames - 1), fps),
                "effective_combat_duration_seconds": round(total_frames / fps, 2),
                "initial_sonkyo": init_s.to_dict(),
                "final_sonkyo": fin_s.to_dict(),
                "sonkyo_intervals": [init_s.to_dict(), fin_s.to_dict()],
                "status_message": "Vídeo curto: rituais de Sonkyō definidos no início e término do vídeo (ajustáveis na edição).",
                "learning_logs": [],
                "learned_samples_total": self.learned_profile.get("samples_count", 0),
            }

        # 1. Nota por frame de cada lutador
        p_prob1 = self.frame_probabilities(pose_history, total_frames)
        if secondary_pose_history:
            p_prob2 = self.frame_probabilities(secondary_pose_history, total_frames)
            combined_probs = np.maximum(p_prob1, p_prob2)
            simultaneous_mask = (p_prob1 >= 0.40) & (p_prob2 >= 0.40)
            combined_probs[simultaneous_mask] = np.clip(combined_probs[simultaneous_mask] + 0.15, 0.0, 1.0)
        else:
            combined_probs = p_prob1

        # 2. Suavização e ponte sobre falhas curtas
        smoothed = np.copy(combined_probs)
        if len(smoothed) >= 3:
            smoothed = np.convolve(smoothed, np.ones(3) / 3.0, mode="same")

        binary_mask = (smoothed >= 0.48)
        gap_limit = 8
        in_gap = False
        gap_start = 0
        for i in range(len(binary_mask)):
            if not binary_mask[i] and not in_gap:
                in_gap = True
                gap_start = i
            elif binary_mask[i] and in_gap:
                in_gap = False
                if i - gap_start <= gap_limit and gap_start > 0:
                    binary_mask[gap_start:i] = True

        # 3. Intervalos
        raw_intervals: list[tuple[int, int, float]] = []
        in_block = False
        block_start = 0
        for f_idx in range(total_frames):
            if binary_mask[f_idx] and not in_block:
                in_block = True
                block_start = f_idx
            elif not binary_mask[f_idx] and in_block:
                in_block = False
                if f_idx - block_start >= self.min_sonkyo_duration_frames:
                    raw_intervals.append((block_start, f_idx, float(np.mean(smoothed[block_start:f_idx]))))
        if in_block and total_frames - block_start >= self.min_sonkyo_duration_frames:
            raw_intervals.append((block_start, total_frames - 1, float(np.mean(smoothed[block_start:total_frames]))))

        merged_intervals: list[SonkyoInterval] = []
        for s_f, e_f, c in raw_intervals:
            if merged_intervals and s_f - merged_intervals[-1].end_frame <= 15:
                last_it = merged_intervals[-1]
                last_it.end_frame = e_f
                last_it.confidence = (last_it.confidence + c) / 2.0
            else:
                merged_intervals.append(SonkyoInterval(s_f, e_f, fps, confidence=c))

        # 4. Sonkyō inicial e final (ou posições padrão, K1/K2)
        half_frames = int(total_frames * 0.50)
        early_candidates = [it for it in merged_intervals if it.start_frame <= half_frames]
        if early_candidates:
            initial_sonkyo = early_candidates[0]
            initial_sonkyo.interval_type = "INITIAL"
            initial_sonkyo.is_detected = True
        else:
            def_init_len = min(int(fps * 1.5), max(self.min_sonkyo_duration_frames, int(total_frames * 0.15)))
            initial_sonkyo = SonkyoInterval(0, max(1, def_init_len), fps, interval_type="INITIAL", confidence=0.50, is_detected=False)
        match_start_frame = min(total_frames - 1, initial_sonkyo.end_frame + 2)

        # O legado tem "else int(total_frames * 0.40)", inalcançável: o inicial sempre existe aqui.
        min_final_start = initial_sonkyo.end_frame + 15
        late_candidates = [it for it in merged_intervals if it.end_frame >= half_frames and it.start_frame >= min_final_start]
        if late_candidates:
            final_sonkyo = late_candidates[-1]
            final_sonkyo.interval_type = "FINAL"
            final_sonkyo.is_detected = True
        else:
            def_fin_len = min(int(fps * 1.5), max(self.min_sonkyo_duration_frames, int(total_frames * 0.15)))
            fin_start_f = max(match_start_frame + 5, total_frames - def_fin_len)
            final_sonkyo = SonkyoInterval(fin_start_f, max(fin_start_f + 1, total_frames - 1), fps, interval_type="FINAL", confidence=0.50, is_detected=False)
        match_end_frame = max(match_start_frame, final_sonkyo.start_frame - 2)

        # 5. Correções manuais e aprendizado (K4)
        learning_logs = []
        if initial_sonkyo_override:
            s_f, e_f = self._override_frames(initial_sonkyo_override, total_frames, fps)
            initial_sonkyo = SonkyoInterval(s_f, e_f, fps, interval_type="INITIAL", confidence=1.0, is_detected=True)
            match_start_frame = min(total_frames - 1, initial_sonkyo.end_frame + 2)
            learn_res = self.learn_from_annotation(pose_history, s_f, e_f, fps, interval_type="INITIAL")
            learning_logs.append(f"Sonkyō Inicial aprendido: {learn_res.get('message', '')}")

        if final_sonkyo_override:
            s_f, e_f = self._override_frames(final_sonkyo_override, total_frames, fps)
            final_sonkyo = SonkyoInterval(s_f, e_f, fps, interval_type="FINAL", confidence=1.0, is_detected=True)
            match_end_frame = max(match_start_frame, final_sonkyo.start_frame - 2)
            learn_res = self.learn_from_annotation(pose_history, s_f, e_f, fps, interval_type="FINAL")
            learning_logs.append(f"Sonkyō Final aprendido: {learn_res.get('message', '')}")

        if match_end_frame <= match_start_frame:
            match_start_frame = 0
            match_end_frame = max(0, total_frames - 1)

        effective_duration = max(0.0, (match_end_frame - match_start_frame) / fps)
        init_detected = initial_sonkyo.is_detected
        fin_detected = final_sonkyo.is_detected

        if initial_sonkyo_override or final_sonkyo_override:
            status_msg = f"Limites de Sonkyō atualizados e aprendidos pelo usuário ({len(learning_logs)} ritual(is) calibrado(s))."
        elif init_detected and fin_detected:
            status_msg = "Combate delimitado por Sonkyō (Início e Fim detectados com sucesso)."
        elif init_detected and not fin_detected:
            status_msg = "Sonkyō Inicial detectado com sucesso. Sonkyō Final posicionado no encerramento do vídeo."
        elif not init_detected and fin_detected:
            status_msg = "Sonkyō Inicial posicionado no início do vídeo. Sonkyō Final detectado com sucesso."
        else:
            status_msg = "Movimentos de Sonkyō definidos no início e término do vídeo (ajustáveis na edição)."

        return {
            "is_bounded": True,
            "has_initial_sonkyo": True,
            "has_final_sonkyo": True,
            "match_start_frame": match_start_frame,
            "match_end_frame": match_end_frame,
            "match_start_timestamp": SonkyoInterval.frame_to_timestamp(match_start_frame, fps),
            "match_end_timestamp": SonkyoInterval.frame_to_timestamp(match_end_frame, fps),
            "effective_combat_duration_seconds": round(effective_duration, 2),
            "initial_sonkyo": initial_sonkyo.to_dict(),
            "final_sonkyo": final_sonkyo.to_dict(),
            "sonkyo_intervals": [it.to_dict() for it in merged_intervals],
            "status_message": status_msg,
            "learning_logs": learning_logs,
            "learned_samples_total": self.learned_profile.get("samples_count", 0),
        }

    @staticmethod
    def _override_frames(override: dict[str, Any], total_frames: int, fps: float) -> tuple[int, int]:
        s_f = override.get("start_frame")
        if s_f is None:
            s_f = SonkyoInterval.timestamp_to_frame(override.get("start_timestamp", "00:00.000"), fps)
        e_f = override.get("end_frame")
        if e_f is None:
            e_f = SonkyoInterval.timestamp_to_frame(override.get("end_timestamp", "00:00.000"), fps)
        s_f = max(0, min(total_frames - 1, int(s_f)))
        e_f = max(s_f, min(total_frames - 1, int(e_f)))
        return s_f, e_f
