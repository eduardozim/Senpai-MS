"""Filtro de falsos disparos do detector de golpes ("Action Spotting").

Origem: legacy/streamlit/src/analytics/multimodal_yuko_datotsu.py (``TemporalActionSpotter``,
v0.4.2.0), portado sem alteração de comportamento (teste diferencial, tolerância 0).

Apesar do nome e do comentário do legado ("TCN / 1D-CNN"), **não é um modelo aprendido**: é uma
regra sobre a velocidade máxima do pulso na janela (achado S4). As "probabilidades" devolvidas
são valores fixos, não estimativas. A interface nova (``strikes.measured``) devolve a regra
aplicada e a velocidade medida, sem probabilidades.

Limitação preservada (S8): a velocidade compara o pulso direito de um frame com o esquerdo do
anterior quando um deles falta.
"""

import math
from typing import Any, ClassVar

import numpy as np


class TemporalActionSpotter:
    """
    Classificador Temporal de Sequência de Poses (Action Spotting TCN / 1D-CNN - Eixo 3.6).
    Classifica a janela de 30 frames de keypoints em 10 classes fundamentais de Kendo:
      1. IDLE_KAMAE
      2. TSUBAZERIAI
      3. SEME_ADVANCE
      4. MEN_ATTACK
      5. KOTE_ATTACK
      6. DO_ATTACK
      7. TSUKI_ATTACK
      8. DEFENSE_BLOCK
      9. COUNTERATTACK
      10. ZANSHIN_RETREAT
    Elimina disparos falsos durante movimentações de guarda, fintas e clinch (Tsubazeriai).
    """

    ACTION_CLASSES: ClassVar[list[str]] = [
        "IDLE_KAMAE", "TSUBAZERIAI", "SEME_ADVANCE",
        "MEN_ATTACK", "KOTE_ATTACK", "DO_ATTACK", "TSUKI_ATTACK",
        "DEFENSE_BLOCK", "COUNTERATTACK", "ZANSHIN_RETREAT"
    ]

    def __init__(self):
        self.window_size = 30

    def classify_sequence(
        self,
        pose_sequence: list[dict[str, Any] | None],
        strike_type_hint: str | None = None,
        is_counterattack: bool = False,
        maai_distance: float | None = None
    ) -> dict[str, Any]:
        """
        Classifica a janela temporal de 30 frames de poses na classe correspondente.
        Aplica convolução cinemática 1D sobre acelerações dos pulsos, elevação e distância.
        """
        if not pose_sequence or len(pose_sequence) < 5:
            return {
                "predicted_class": "IDLE_KAMAE",
                "confidence": 0.50,
                "is_valid_strike_action": False,
                "probabilities": {c: 0.10 for c in self.ACTION_CLASSES}
            }

        # Extrair série temporal 1D de velocidades de pulso e elevações
        wrist_vels = []
        wrist_heights = []
        for i in range(1, len(pose_sequence)):
            curr = pose_sequence[i]
            prev = pose_sequence[i - 1]
            if curr and prev:
                cw = curr.get("RIGHT_WRIST") or curr.get("LEFT_WRIST") or {}
                pw = prev.get("RIGHT_WRIST") or prev.get("LEFT_WRIST") or {}
                if "x" in cw and "x" in pw:
                    v = math.hypot(float(cw["x"]) - float(pw["x"]), float(cw["y"]) - float(pw["y"]))
                    wrist_vels.append(v)
                    wrist_heights.append(float(cw["y"]))

        max_vel = float(np.max(wrist_vels)) if wrist_vels else 0.0
        avg_h = float(np.mean(wrist_heights)) if wrist_heights else 0.5

        # 1. Detecção de Tsubazeriai (Clinch próximo prolongado com baixa velocidade de golpe)
        if maai_distance is not None and maai_distance < 0.16 and max_vel < 0.020:
            pred_cls = "TSUBAZERIAI"
            conf = 0.92
        # 2. Detecção de Contrataque
        elif is_counterattack and max_vel > 0.010:
            pred_cls = "COUNTERATTACK"
            conf = 0.88
        # 3. Ataques Rápidos por Tipo (velocidade dos pulsos > 0.010)
        elif max_vel > 0.010:
            st = (strike_type_hint or "MEN").upper()
            if "KOTE" in st or (avg_h > 0.45 and avg_h < 0.55 and "MEN" not in st):
                pred_cls = "KOTE_ATTACK"
            elif "DO" in st or (avg_h >= 0.55 and "MEN" not in st):
                pred_cls = "DO_ATTACK"
            elif "TSUKI" in st:
                pred_cls = "TSUKI_ATTACK"
            else:
                pred_cls = "MEN_ATTACK"
            conf = 0.90
        # 4. Avanço de Seme
        elif max_vel > 0.005:
            pred_cls = "SEME_ADVANCE"
            conf = 0.78
        # 5. Guarda / Repouso
        else:
            pred_cls = "IDLE_KAMAE"
            conf = 0.85

        is_strike = pred_cls in ["MEN_ATTACK", "KOTE_ATTACK", "DO_ATTACK", "TSUKI_ATTACK", "COUNTERATTACK"]

        probs = {c: 0.02 for c in self.ACTION_CLASSES}
        probs[pred_cls] = round(conf, 2)
        rem = round((1.0 - conf) / (len(self.ACTION_CLASSES) - 1), 3)
        for c in self.ACTION_CLASSES:
            if c != pred_cls:
                probs[c] = rem

        return {
            "predicted_class": pred_cls,
            "confidence": round(conf, 3),
            "is_valid_strike_action": is_strike,
            "probabilities": probs,
            "suppress_false_trigger": pred_cls in ["TSUBAZERIAI", "IDLE_KAMAE", "SEME_ADVANCE"]
        }
