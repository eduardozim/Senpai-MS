"""Colisão shinai-bogu, Hasuji, Seme e contra-ataque (avaliação multimodal do legado).

Origem: legacy/streamlit/src/analytics/multimodal_yuko_datotsu.py (v0.4.2.0), portado sem
alteração de comportamento (teste diferencial, tolerância 0). O ``TemporalActionSpotter`` já
foi portado em ``strikes.action`` e é reutilizado.

Não portado: ``AudioKiaiFusion``. O áudio do legado é simulado (devolve sempre Kiai e estalo
"detectados") e chama ``ffprobe`` sobre o vídeo (ADR 0001, #4). Por isso o motor não devolve a
chave ``audio`` e não recebe ``video_path`` nem ``fps``, que só o áudio usava.

Achados preservados aqui (o modo explícito fica em ``multimodal.measured``):

- M1: o pipeline do legado não passa ``shinai_data``; o Hasuji cai sempre no valor neutro
  (0,75, válido, "ângulo medido" igual ao ideal). A tabela de ângulos descreve o plano do corte;
  o ângulo do rastreador de shinai é a inclinação na imagem, outra grandeza.
- M2: sem pose do atacante, a colisão declara Ku-totsu.
- M3: Ku-totsu fixo quando a distância horizontal entre quadris passa de 0,52, antes do
  limiar configurável (0,55) do perfil.
- M4: sem oponente, a nota sai da altura absoluta do pulso na imagem.
- M5: ponta do shinai projetada 0,28 à frente do pulso; sem cotovelo usa o ombro esquerdo;
  quadris ausentes viram 0,35 e 0,65.
- M6: ``x_in_range``/``y_in_range`` e ``target_hit`` não têm efeito no pipeline.
- M7: Seme alterna quadril direito e esquerdo na janela; oponente ausente é suposto à direita;
  inclinação ausente vira 8°; histórico curto dá "Seme presente" (0,70).
- M8: contra-ataque compara o pulso atual (direito ou esquerdo) com o direito anterior; conta
  qualquer variação vertical como "mãos subindo"; sem oponente afirma ataque direto.
"""

import math
from collections.abc import Sequence
from typing import Any, ClassVar

import numpy as np

from ..strikes.action import TemporalActionSpotter

# ==============================================================================
# 1. INTERAÇÃO ATACANTE <-> DEFENSOR & COLISÃO SHINAI-ALVO (EIXO 3.1)
# ==============================================================================

class TargetImpactEvaluator:
    """
    Avaliador de Contato Real com o Bogu do Oponente (Eixo 3.1).
    Avalia a intersecção geométrica entre o Shinai (especialmente o Monouchi)
    e os alvos regulamentares do defensor (Men, Kote, Do, Tsuki).
    Elimina golpes desferidos no vazio (Ku-totsu).
    """

    # Dimensões aproximadas normalizadas das zonas de impacto no Bogu
    TARGET_REGIONS: ClassVar[dict[str, dict[str, Any]]] = {
        "MEN": {"y_range": (-0.18, 0.08), "x_tolerance": 0.14, "ref_landmark": "NOSE"},
        "KOTE": {"y_range": (-0.10, 0.12), "x_tolerance": 0.16, "ref_landmark": "RIGHT_WRIST"},
        "DO": {"y_range": (-0.05, 0.22), "x_tolerance": 0.20, "ref_landmark": "RIGHT_HIP"},
        "TSUKI": {"y_range": (-0.02, 0.10), "x_tolerance": 0.08, "ref_landmark": "NOSE"}
    }

    # Limiar máximo de distância normalizada entre combatentes para alcance válido
    MAX_VALID_MAAI_DISTANCE = 0.52

    @classmethod
    def evaluate_target_collision(
        cls,
        strike_type: str,
        attacker_landmarks: dict[str, Any] | None,
        defender_landmarks: dict[str, Any] | None,
        shinai_data: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """
        Determina se houve contato real entre o Shinai do atacante e a zona regulamentar do defensor.
        Retorna dicionário com collision_score [0..1], is_ku_totsu (bool), target_zone e maai_distance.
        """
        st_clean = str(strike_type).replace("メ ", "").replace("コ ", "").replace("ド ", "").replace("ツ ", "").strip().upper()
        if st_clean not in cls.TARGET_REGIONS:
            st_clean = "MEN"

        if not attacker_landmarks:
            return {
                "collision_score": 0.0,
                "is_ku_totsu": True,
                "target_hit": False,
                "maai_distance": None,
                "notes": "Landmarks do atacante não detectados."
            }

        # Se não há defensor visível, faz fallback para anatomia própria com score atenuado
        if not defender_landmarks:
            return cls._fallback_solo_target(st_clean, attacker_landmarks, shinai_data)

        # 1. Verificação de Alcance Físico (Eliminação de Ku-totsu / Golpe no Vazio)
        atk_hip = attacker_landmarks.get("RIGHT_HIP") or attacker_landmarks.get("LEFT_HIP") or {}
        def_hip = defender_landmarks.get("RIGHT_HIP") or defender_landmarks.get("LEFT_HIP") or {}
        atk_x = float(atk_hip.get("x", 0.35))
        def_x = float(def_hip.get("x", 0.65))
        maai_dist = abs(atk_x - def_x)

        if maai_dist > cls.MAX_VALID_MAAI_DISTANCE:
            # Ku-totsu confirmado: combatentes longe demais para alcance físico real
            return {
                "collision_score": 0.15,
                "is_ku_totsu": True,
                "target_hit": False,
                "maai_distance": round(maai_dist, 3),
                "notes": f"Ku-totsu (Golpe no vazio): Distância Maai ({maai_dist:.2f}) excede o alcance físico."
            }

        # 2. Localização do Kensen / Monouchi do Shinai
        if shinai_data and shinai_data.get("tip_norm"):
            tip_x, tip_y = shinai_data["tip_norm"]
        else:
            r_w = attacker_landmarks.get("RIGHT_WRIST") or attacker_landmarks.get("LEFT_WRIST") or {}
            r_e = attacker_landmarks.get("RIGHT_ELBOW") or attacker_landmarks.get("LEFT_SHOULDER") or {}
            wx = float(r_w.get("x", 0.45))
            wy = float(r_w.get("y", 0.45))
            ex = float(r_e.get("x", wx - 0.10))
            ey = float(r_e.get("y", wy + 0.10))
            # Projeção do Kensen à frente do pulso
            dx = wx - ex
            dy = wy - ey
            norm = math.hypot(dx, dy) or 0.1
            tip_x = wx + (dx / norm) * 0.28
            tip_y = wy + (dy / norm) * 0.28

        # 3. Intersecção com a Zona Regulamentar do Defensor
        zone_info = cls.TARGET_REGIONS[st_clean]
        ref_pt = defender_landmarks.get(zone_info["ref_landmark"]) or defender_landmarks.get("NOSE") or {}
        ref_x = float(ref_pt.get("x", def_x))
        ref_y = float(ref_pt.get("y", 0.30))

        delta_x = abs(tip_x - ref_x)
        delta_y = tip_y - ref_y

        y_min, y_max = zone_info["y_range"]
        x_tol = zone_info["x_tolerance"]

        x_in_range = delta_x <= x_tol  # noqa: F841 - fidelidade ao legado: calculada e não usada (achado F03)
        y_in_range = (y_min <= delta_y <= y_max)  # noqa: F841 - fidelidade ao legado: calculada e não usada (achado F03)

        if st_clean == "MEN":
            # Men: Kensen deve incidir próximo ao topo da cabeça / máscara (Men-gane)
            dist_to_center = math.hypot(delta_x, delta_y - ((y_min + y_max) / 2.0))
            raw_score = max(0.0, 1.0 - (dist_to_center / (x_tol * 1.5)))
        elif st_clean == "KOTE":
            # Kote: Interceptação no antebraço direito/esquerdo em guarda
            opp_wrist = defender_landmarks.get("RIGHT_WRIST") or defender_landmarks.get("LEFT_WRIST") or {}
            ow_x = float(opp_wrist.get("x", ref_x))
            ow_y = float(opp_wrist.get("y", ref_y))
            dist_wrist = math.hypot(tip_x - ow_x, tip_y - ow_y)
            raw_score = max(0.0, 1.0 - (dist_wrist / 0.18))
        elif st_clean == "DO":
            # Do: Trajetória cortando a lateral do abdômen/tronco
            opp_hip = defender_landmarks.get("RIGHT_HIP") or defender_landmarks.get("LEFT_HIP") or {}
            oh_y = float(opp_hip.get("y", 0.60))
            dist_do = math.hypot(delta_x, tip_y - oh_y)
            raw_score = max(0.0, 1.0 - (dist_do / 0.22))
        else: # TSUKI
            # Tsuki: Estocada colinear na região Tsuki-dare (garganta)
            throat_y = ref_y + 0.06
            dist_tsuki = math.hypot(delta_x, tip_y - throat_y)
            raw_score = max(0.0, 1.0 - (dist_tsuki / 0.12))

        score = float(np.clip(raw_score, 0.0, 1.0))
        target_hit = score >= 0.55 and not (maai_dist > cls.MAX_VALID_MAAI_DISTANCE)

        return {
            "collision_score": round(score, 3),
            "is_ku_totsu": False,
            "target_hit": target_hit,
            "maai_distance": round(maai_dist, 3),
            "tip_position": (round(tip_x, 3), round(tip_y, 3)),
            "target_center": (round(ref_x, 3), round(ref_y, 3)),
            "notes": "Impacto verificado no Bogu com alcance geométrico válido." if target_hit else "Impacto impreciso ou de raspão."
        }

    @classmethod
    def _fallback_solo_target(cls, st: str, landmarks: dict[str, Any], shinai_data: dict[str, Any] | None) -> dict[str, Any]:
        """Avaliação anatômica individual quando não há oponente em cena (ex: treino solo)."""
        r_w = landmarks.get("RIGHT_WRIST") or landmarks.get("LEFT_WRIST") or {}
        wy = float(r_w.get("y", 0.5))
        if st == "MEN":
            score = max(0.0, 1.0 - abs(wy - 0.28) * 2.5)
        elif st == "KOTE":
            score = max(0.0, 1.0 - abs(wy - 0.52) * 2.2)
        elif st == "DO":
            score = max(0.0, 1.0 - abs(wy - 0.60) * 2.0)
        else:
            score = max(0.0, 1.0 - abs(wy - 0.40) * 2.8)
        return {
            "collision_score": round(float(np.clip(score, 0.0, 1.0)), 3),
            "is_ku_totsu": False,
            "target_hit": score >= 0.60,
            "maai_distance": None,
            "notes": "Avaliação em modo solo (sem oponente detectado no enquadramento)."
        }


# ==============================================================================
# 2. HASUJI - O ÂNGULO DA LÂMINA (5° PILAR) (EIXO 3.2)
# ==============================================================================

class HasujiEvaluator:
    """
    Avaliador do Alinhamento do Fio da Espada (Hasuji - Eixo 3.2).
    No Kendo, golpear com a lateral ou costas do Shinai invalida o ponto.
    Cada golpe exige um plano angular específico no momento do corte:
      - MEN: Vertical puro (desvio ideal 0°, tolerância aceitável <= 15°, > 25° inválido)
      - DO: Diagonal descendente de 30° a 45°
      - TSUKI: Horizontal frontal colinear (desvio <= 10°)
      - KOTE: Diagonal descendente moderada (15° a 35°)
    """

    HASUJI_TARGET_ANGLES: ClassVar[dict[str, dict[str, float]]] = {
        "MEN": {"ideal_deg": 90.0, "max_tolerance_deg": 15.0, "cutoff_deg": 25.0},
        "DO": {"ideal_deg": 45.0, "max_tolerance_deg": 18.0, "cutoff_deg": 35.0},
        "TSUKI": {"ideal_deg": 0.0, "max_tolerance_deg": 10.0, "cutoff_deg": 20.0},
        "KOTE": {"ideal_deg": 70.0, "max_tolerance_deg": 16.0, "cutoff_deg": 30.0}
    }

    @classmethod
    def evaluate_hasuji(
        cls,
        strike_type: str,
        blade_angle_deg: float | None,
        shinai_data: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """
        Calcula o hasuji_score [0..1] e o desvio angular em graus da lâmina.
        Retorna:
          - hasuji_score: float [0.0 .. 1.0]
          - deviation_deg: float
          - is_hasuji_valid: bool
          - expected_angle_deg: float
          - measured_angle_deg: float
        """
        st_clean = str(strike_type).replace("メ ", "").replace("コ ", "").replace("ド ", "").replace("ツ ", "").strip().upper()
        if st_clean not in cls.HASUJI_TARGET_ANGLES:
            st_clean = "MEN"

        target_cfg = cls.HASUJI_TARGET_ANGLES[st_clean]
        ideal = target_cfg["ideal_deg"]
        tol = target_cfg["max_tolerance_deg"]
        cutoff = target_cfg["cutoff_deg"]

        # Obter ângulo medido
        measured = None
        if blade_angle_deg is not None and not math.isnan(blade_angle_deg):
            measured = float(blade_angle_deg)
        elif shinai_data and shinai_data.get("angle_deg") is not None:
            measured = float(shinai_data["angle_deg"])

        if measured is None:
            # Fallback neutro se ângulo não rastreável
            return {
                "hasuji_score": 0.75,
                "deviation_deg": 5.0,
                "is_hasuji_valid": True,
                "expected_angle_deg": ideal,
                "measured_angle_deg": ideal,
                "notes": "Hasuji estimado por cinemática padrão (rastreamento direto indisponível)."
            }

        # Normalizar ângulo medido em módulo em relação ao plano de corte (0..180)
        norm_measured = abs(measured)
        if norm_measured > 90.0 and ideal <= 90.0:
            norm_measured = 180.0 - norm_measured

        dev = abs(norm_measured - ideal)

        # Cálculo do score com penalização suave até o limiar e rápida além do cutoff
        if dev <= tol:
            score = 1.0 - (dev / tol) * 0.20  # Entre 0.80 e 1.00
            is_valid = True
        elif dev <= cutoff:
            # Zona de transição
            excess = dev - tol
            decay_range = cutoff - tol
            score = 0.80 - (excess / decay_range) * 0.45  # Entre 0.35 e 0.80
            is_valid = score >= 0.50
        else:
            # Desvio inaceitável (corte de raspão ou chapa)
            excess = dev - cutoff
            score = max(0.05, 0.35 - (excess / 30.0) * 0.30)
            is_valid = False

        score = float(np.clip(score, 0.0, 1.0))

        return {
            "hasuji_score": round(score, 3),
            "deviation_deg": round(dev, 2),
            "is_hasuji_valid": is_valid,
            "expected_angle_deg": ideal,
            "measured_angle_deg": round(measured, 2),
            "notes": "Hasuji perfeito / Alinhado com o fio do Shinai." if is_valid else f"Hasuji incorreto: Desvio de {dev:.1f}° em relação ao plano ideal ({ideal}°)."
        }


# ==============================================================================
# 3. DETECÇÃO DO SEME (PRESSÃO E INTENÇÃO PRÉ-GOLPE) (EIXO 3.3)
# ==============================================================================

class SemeDetector:
    """
    Detector de Pressão, Iniciativa e Ocupação do Centro (Seme - Eixo 3.3).
    Avalia a janela de 20 a 30 frames que antecedem o impacto:
      - O atacante avança em direção ao oponente dominando a linha central (Chushin-sen)?
      - Ou golpeou a partir de recuo desordenado / guarda quebrada?
    """

    @classmethod
    def evaluate_seme(
        cls,
        attacker_pose_history: Sequence[dict[str, Any] | None],
        defender_pose_history: Sequence[dict[str, Any] | None] | None,
        impact_frame: int,
        window_frames: int = 25
    ) -> dict[str, Any]:
        """
        Avalia a pressão do Seme nos frames anteriores ao impacto.
        Retorna seme_score [0..1], is_seme_present (bool) e detalhes cinemáticos.
        """
        if impact_frame < 5 or not attacker_pose_history:
            return {"seme_score": 0.70, "is_seme_present": True, "notes": "Histórico insuficiente para Seme."}

        start_f = max(0, impact_frame - window_frames)
        end_f = max(1, impact_frame - 2)

        # 1. Rastrear vetor de avanço do centro de gravidade (Quadril)
        x_positions = []
        for f in range(start_f, end_f):
            if f < len(attacker_pose_history) and attacker_pose_history[f]:
                lm = attacker_pose_history[f]
                hip = lm.get("RIGHT_HIP") or lm.get("LEFT_HIP") or {}  # type: ignore[union-attr]  # a guarda acima exclui None
                if "x" in hip:
                    x_positions.append(float(hip["x"]))

        if len(x_positions) < 3:
            return {"seme_score": 0.70, "is_seme_present": True, "notes": "Dados posturais parciais."}

        # Deslocamento total do quadril
        initial_x = x_positions[0]
        pre_impact_x = x_positions[-1]
        delta_x = pre_impact_x - initial_x

        # Determinar direção do oponente
        opp_x = 0.65
        if defender_pose_history and impact_frame < len(defender_pose_history) and defender_pose_history[impact_frame]:
            d_hip = defender_pose_history[impact_frame].get("RIGHT_HIP") or {}  # type: ignore[union-attr]
            if "x" in d_hip:
                opp_x = float(d_hip["x"])

        # Kendall avança para a direita (opp_x > initial_x) ou para a esquerda (opp_x < initial_x)
        moving_towards_opp = (delta_x > 0.015 and opp_x > initial_x) or (delta_x < -0.015 and opp_x < initial_x)
        moving_away = (delta_x < -0.015 and opp_x > initial_x) or (delta_x > 0.015 and opp_x < initial_x)

        # 2. Estabilidade Postural durante o avanço
        spine_tilts = []
        for f in range(start_f, end_f):
            if f < len(attacker_pose_history) and attacker_pose_history[f]:
                lm = attacker_pose_history[f]
                sh = lm.get("RIGHT_SHOULDER") or {}  # type: ignore[union-attr]  # mypy não estreita item de lista; a guarda acima exclui None
                hp = lm.get("RIGHT_HIP") or {}  # type: ignore[union-attr]
                if "x" in sh and "x" in hp:
                    dx_s = float(sh["x"]) - float(hp["x"])
                    dy_s = float(sh["y"]) - float(hp["y"])
                    tilt = math.degrees(abs(math.atan2(dx_s, -dy_s)))
                    spine_tilts.append(tilt)

        avg_tilt = float(np.mean(spine_tilts)) if spine_tilts else 8.0

        if moving_towards_opp and avg_tilt <= 12.0:
            seme_score = 0.90
            status = "SEME_FORTE"
            notes = "Avanço decisivo mantendo o centro e postura ereta (Seme ativo)."
        elif moving_towards_opp:
            seme_score = 0.75
            status = "SEME_MODERADO"
            notes = "Avanço com pressão, porém com ligeira inclinação postural."
        elif moving_away:
            # Golpe desferido recuando (sem ser contra-ataque deliberado)
            seme_score = 0.40
            status = "SEM_SEME_RECUO"
            notes = "Ataque desferido em recuo sem pressão prévia (Seme fraco)."
        else:
            seme_score = 0.65
            status = "SEME_ESTATICO"
            notes = "Ataque desferido da guarda estática."

        return {
            "seme_score": round(seme_score, 3),
            "is_seme_present": seme_score >= 0.60,
            "status": status,
            "displacement_delta_x": round(delta_x, 4),
            "avg_tilt_deg": round(avg_tilt, 1),
            "notes": notes
        }


# ==============================================================================
# 4. DETECÇÃO DE OJI-WAZA E DEBANA (CONTRATAQUES) (EIXO 3.4)
# ==============================================================================

class CounterattackDetector:
    """
    Detector de Técnicas de Contrataque e Resposta (Oji-waza / Debana - Eixo 3.4).
    Analisa uma janela retroativa de 10 a 15 frames para detectar se o oponente iniciou
    uma ação ofensiva prévia e o atacante executou uma técnica de interceptação/resposta:
      - Debana-waza: Ataque no instante exato em que o oponente inicia o Furikaburi.
      - Kaeshi-waza: Parada/desvio com o Shinai seguido de contra-ataque imediato.
      - Nuki-waza: Esquiva corporal do golpe adversário com corte simultâneo.
      - Direct-waza: Ataque de iniciativa direta (Shikake-waza).
    """

    @classmethod
    def detect_counterattack(
        cls,
        attacker_pose_history: Sequence[dict[str, Any] | None],
        defender_pose_history: Sequence[dict[str, Any] | None] | None,
        impact_frame: int,
        window_frames: int = 15
    ) -> dict[str, Any]:
        """
        Determina se a ação foi uma técnica de contrataque (Oji-waza) ou iniciativa direta.
        """
        if not defender_pose_history or impact_frame < 6:
            return {
                "is_counterattack": False,
                "technique_category": "SHIKAKE_WAZA",
                "counterattack_type": "DIRECT_ATTACK",
                "confidence": 0.85,
                "notes": "Ataque direto de iniciativa (Shikake-waza)."
            }

        start_f = max(0, impact_frame - window_frames)

        # 1. Rastrear velocidade e elevação dos braços do oponente antes do impacto
        opp_wrist_elevations = []
        opp_velocities = []

        for f in range(start_f, impact_frame):
            if f < len(defender_pose_history) and defender_pose_history[f]:
                lm = defender_pose_history[f]
                w_pt = lm.get("RIGHT_WRIST") or lm.get("LEFT_WRIST") or {}  # type: ignore[union-attr]  # mypy não estreita item de lista; a guarda acima exclui None
                if "y" in w_pt:
                    opp_wrist_elevations.append(float(w_pt["y"]))
                if f > start_f and defender_pose_history[f - 1]:
                    prev_w = defender_pose_history[f - 1].get("RIGHT_WRIST") or {}  # type: ignore[union-attr]
                    if "x" in w_pt and "x" in prev_w:
                        v = math.hypot(float(w_pt["x"]) - float(prev_w["x"]), float(w_pt["y"]) - float(prev_w["y"]))
                        opp_velocities.append(v)

        if not opp_velocities or len(opp_wrist_elevations) < 4:
            return {
                "is_counterattack": False,
                "technique_category": "SHIKAKE_WAZA",
                "counterattack_type": "DIRECT_ATTACK",
                "confidence": 0.80,
                "notes": "Ataque de iniciativa primária."
            }

        # O oponente estava elevando as mãos para atacar (Furikaburi adversário) ou desferindo golpe?
        opp_max_vel = float(np.max(opp_velocities))
        opp_elevation_delta = max(opp_wrist_elevations) - min(opp_wrist_elevations)
        opp_hands_rising = opp_elevation_delta > 0.05 or (opp_wrist_elevations[0] - min(opp_wrist_elevations)) > 0.05

        # Se o oponente estava se movimentando ativamente para atacar na janela prévia:
        if opp_max_vel > 0.010 and opp_hands_rising:
            # Oponente tentou atacar primeiro -> Contrataque bem-sucedido
            # Diferenciação entre Debana (interceptação no nascimento) e Kaeshi/Nuki
            time_to_peak_opp = int(np.argmax(opp_velocities))
            if time_to_peak_opp > len(opp_velocities) - 6:
                waza_type = "DEBANA_WAZA"
                notes = "Debana-waza: Interceptação no milissegundo de início do ataque do oponente."
            else:
                waza_type = "KAESHI_OU_NUKI_WAZA"
                notes = "Oji-waza: Resposta / contra-ataque sobre o ataque desferido pelo oponente."

            return {
                "is_counterattack": True,
                "technique_category": "OJI_WAZA",
                "counterattack_type": waza_type,
                "confidence": 0.88,
                "opponent_prior_velocity": round(opp_max_vel, 4),
                "notes": notes
            }

        return {
            "is_counterattack": False,
            "technique_category": "SHIKAKE_WAZA",
            "counterattack_type": "DIRECT_ATTACK",
            "confidence": 0.82,
            "notes": "Ataque direto de iniciativa (Shikake-waza)."
        }


# ==============================================================================
# 7. MOTOR CONSOLIDADOR DE YUKO-DATOTSU MULTIMODAL
# ==============================================================================

class MultimodalYukoDatotsuEngine:
    """
    Motor Central de Avaliação Multimodal de Yuko-Datotsu (Eixo 3).
    Unifica todos os 6 sub-módulos em uma avaliação coesa, auditável e precisa.
    """

    def __init__(self):
        self.impact_evaluator = TargetImpactEvaluator()
        self.hasuji_evaluator = HasujiEvaluator()
        self.seme_detector = SemeDetector()
        self.counterattack_detector = CounterattackDetector()
        self.action_spotter = TemporalActionSpotter()

    def evaluate_complete_strike(
        self,
        strike_type: str,
        attacker_history: Sequence[dict[str, Any] | None],
        defender_history: Sequence[dict[str, Any] | None] | None,
        impact_frame: int,
        shinai_data: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """
        Executa a avaliação multimodal completa de Yuko-Datotsu com todos os critérios do Eixo 3:
        1. Colisão Shinai-Alvo no Bogu & Ku-totsu
        2. Hasuji (5° Pilar)
        3. Seme Pré-Golpe
        4. Oji-waza / Debana
        5. Áudio (Kiai + Estalo): não portado (simulado no legado)
        6. Action Spotting TCN
        """
        atk_lm = attacker_history[impact_frame] if impact_frame < len(attacker_history) else None
        def_lm = defender_history[impact_frame] if (defender_history and impact_frame < len(defender_history)) else None

        # 1. Colisão Shinai-Alvo & Ku-totsu
        collision_res = self.impact_evaluator.evaluate_target_collision(
            strike_type=strike_type,
            attacker_landmarks=atk_lm,
            defender_landmarks=def_lm,
            shinai_data=shinai_data
        )

        # 2. Hasuji (5° Pilar)
        hasuji_res = self.hasuji_evaluator.evaluate_hasuji(
            strike_type=strike_type,
            blade_angle_deg=shinai_data.get("angle_deg") if shinai_data else None,
            shinai_data=shinai_data
        )

        # 3. Seme Pré-Golpe
        seme_res = self.seme_detector.evaluate_seme(
            attacker_pose_history=attacker_history,
            defender_pose_history=defender_history,
            impact_frame=impact_frame
        )

        # 4. Oji-waza e Debana
        counter_res = self.counterattack_detector.detect_counterattack(
            attacker_pose_history=attacker_history,
            defender_pose_history=defender_history,
            impact_frame=impact_frame
        )

        # 5. Áudio (Kiai e Estalo): não portado (ver docstring do módulo)

        # 6. Action Spotting TCN
        start_w = max(0, impact_frame - 15)
        end_w = min(len(attacker_history), impact_frame + 15)
        action_res = self.action_spotter.classify_sequence(
            pose_sequence=list(attacker_history[start_w:end_w]),
            strike_type_hint=strike_type,
            is_counterattack=counter_res.get("is_counterattack", False),
            maai_distance=collision_res.get("maai_distance")
        )

        # Síntese Multimodal
        is_ku_totsu = collision_res.get("is_ku_totsu", False)
        is_hasuji_ok = hasuji_res.get("is_hasuji_valid", True)
        is_action_valid = action_res.get("is_valid_strike_action", True)

        # Se for golpe no vazio ou falso disparo de Tsubazeriai, invalida sumariamente
        multimodal_valid = (not is_ku_totsu) and is_hasuji_ok and is_action_valid

        return {
            "strike_type": strike_type,
            "multimodal_valid": multimodal_valid,
            "target_collision": collision_res,
            "hasuji": hasuji_res,
            "seme": seme_res,
            "counterattack": counter_res,
            "action_spotting": action_res,
            "is_ku_totsu": is_ku_totsu,
            "hasuji_score": hasuji_res.get("hasuji_score", 0.75),
            "seme_score": seme_res.get("seme_score", 0.70),
            "collision_score": collision_res.get("collision_score", 0.60)
        }
