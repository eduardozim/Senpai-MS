"""Avaliação multimodal e câmera com medição explícita (regras aprovadas em 2026-12-09, #25).

Mesmas fórmulas e limiares de ``yuko`` e ``camera`` (cópias do legado), com estas mudanças:

- **M1, Hasuji:** não é medido. O legado nunca o mede (0,75 para todo golpe) e o ângulo do
  rastreador de shinai é a inclinação na imagem, não o fio. ``measure_hasuji`` devolve "não
  medido"; no veredito o Hasuji passou a ser pilar opcional (``kendo-rules``).
- **M2/M4, colisão:** sem atacante ou sem oponente, a colisão fica não medida (o legado declara
  Ku-totsu sem atacante e, sem oponente, dá nota pela altura absoluta do pulso).
- **M5, só pontos observados:** quadril, pulso, cotovelo e referência do alvo precisam ter sido
  observados; pulso e cotovelo do mesmo lado. A ponta do shinai vem do rastreador
  (``kensen``) quando detectada; senão é projetada a partir do antebraço observado (0,28 da
  imagem, como no legado) e a colisão é marcada como aproximação.
- **M3, evidência:** o Maai horizontal e o limite fixo de 0,52 são devolvidos com o resultado.
  O limite não muda.
- **M7, Seme:** ponto médio dos dois quadris observados em toda a janela (sem alternar lados),
  oponente observado, inclinação só quando observada, janelas no fps real. É sempre aproximação:
  mede deslocamento do quadril, não intenção. Não entra no veredito.
- **M8, contra-ataque:** só o pulso direito do oponente, janelas e velocidade no fps real; sem
  dados do oponente o resultado é "não determinado" (``None``), não "ataque direto". A regra de
  "mãos subindo" (qualquer variação vertical acima de 0,05) é mantida.
- **M9, Action Spotting:** a supressão por Tsubazeriai usa o Maai medido, como no motor do legado.
  Janela sem nenhum par de pulsos observados não suprime (o legado a trata como guarda parada).
- **C1/C2/C3, câmera:** ângulo só com pontos observados (sem 65° padrão), sempre marcado como
  heurística não calibrada; sem ângulo, a postura é avaliada sem compensação e isso fica no
  detalhe. O "Maai 3D" é a distância entre quadris na imagem (não há profundidade); continua no
  mesmo campo e com o mesmo limiar (0,55), e sem os dois quadris não é medido.
- **C4:** sem percentuais de confiabilidade nem reconstrução 3D; ficam a categoria e as dicas
  de enquadramento.

As poses devem conter só pontos observados (``measured.observed`` / ``observed_track``).
Com fps = 1000/33,3 e poses completas, os valores são os do legado.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from ..measured import Measurement, measure_posture
from ..strikes.measured import ActionCheck, Timing, check_action
from .camera import CameraQualityDiagnostic
from .yuko import HasujiEvaluator, TargetImpactEvaluator

Pose = Optional[Mapping[str, Mapping[str, Any]]]

# Constantes do legado (multimodal_yuko_datotsu.py, camera_invariance.py), em frames de 30 fps
# quando são janelas.
KU_TOTSU_HIP_DISTANCE = TargetImpactEvaluator.MAX_VALID_MAAI_DISTANCE  # 0,52 (M3)
KENSEN_PROJECTION = 0.28
SEME_WINDOW = 25
SEME_GAP = 2
SEME_MIN_IMPACT = 5
SEME_MIN_SAMPLES = 3
SEME_DISPLACEMENT = 0.015     # deslocamento total na janela: não depende do fps
SEME_TILT_OK = 12.0
COUNTER_WINDOW = 15
COUNTER_MIN_IMPACT = 6
COUNTER_MIN_ELEVATIONS = 4
COUNTER_VELOCITY = 0.010      # deslocamento por frame de 30 fps
COUNTER_ELEVATION = 0.05
COUNTER_DEBANA_TAIL = 6
ACTION_HALF_WINDOW = 15
TSUBAZERIAI_MAAI = 0.16
TSUBAZERIAI_VELOCITY = 0.020  # deslocamento por frame de 30 fps
SOLO_FRONTAL_WIDTH = 0.17
SOLO_LATERAL_WIDTH = 0.09

STRIKE_TYPES = ("MEN", "KOTE", "DO", "TSUKI")


def _pt(lm: Pose, key: str) -> Optional[Mapping[str, Any]]:
    if not lm:
        return None
    p = lm.get(key)
    if p and "x" in p and "y" in p:
        return p
    return None


def _first(lm: Pose, *keys: str) -> Optional[Mapping[str, Any]]:
    for key in keys:
        p = _pt(lm, key)
        if p is not None:
            return p
    return None


def _both(lm: Pose, right: str, left: str) -> Optional[Tuple[Mapping[str, Any], Mapping[str, Any]]]:
    r, lf = _pt(lm, right), _pt(lm, left)
    return (r, lf) if r is not None and lf is not None else None


def _hip_mid_x(lm: Pose) -> Optional[float]:
    hips = _both(lm, "RIGHT_HIP", "LEFT_HIP")
    return None if hips is None else (float(hips[0]["x"]) + float(hips[1]["x"])) / 2.0


def normalize_strike_type(strike_type: Optional[str]) -> Optional[str]:
    """Tira o prefixo em katakana do legado; tipo desconhecido ou ausente vira ``None``."""
    if strike_type is None:
        return None
    st = str(strike_type).replace("メ ", "").replace("コ ", "").replace("ド ", "").replace("ツ ", "").strip().upper()
    return st if st in STRIKE_TYPES else None


# --- Colisão shinai-bogu (M2, M3, M4, M5) -----------------------------------------------------

@dataclass(frozen=True)
class Collision:
    score: Optional[float]
    reason: Optional[str] = None
    is_ku_totsu: Optional[bool] = None      # None: não determinado
    maai_2d: Optional[float] = None         # |x do quadril do atacante - x do oponente|, 3 casas
    kensen_source: Optional[str] = None     # "shinai" (rastreador) ou "projetado" (antebraço)
    tip: Optional[Tuple[float, float]] = None
    target_center: Optional[Tuple[float, float]] = None
    ku_totsu_limit: float = KU_TOTSU_HIP_DISTANCE

    @property
    def measured(self) -> bool:
        return self.score is not None

    @property
    def approximation(self) -> bool:
        return self.kensen_source == "projetado"


def _kensen(attacker: Pose, kensen: Optional[Tuple[float, float]]) -> Tuple[Optional[Tuple[float, float]], Optional[str], Optional[str]]:
    """Ponta do shinai: do rastreador ou projetada pelo antebraço observado (mesmo lado)."""
    if kensen is not None:
        return (float(kensen[0]), float(kensen[1])), "shinai", None
    for wrist_key, elbow_key in (("RIGHT_WRIST", "RIGHT_ELBOW"), ("LEFT_WRIST", "LEFT_ELBOW")):
        w, e = _pt(attacker, wrist_key), _pt(attacker, elbow_key)
        if w is None or e is None:
            continue
        wx, wy = float(w["x"]), float(w["y"])
        dx, dy = wx - float(e["x"]), wy - float(e["y"])
        norm = math.hypot(dx, dy)
        if norm == 0:
            return None, None, "antebraco_degenerado"
        return (wx + (dx / norm) * KENSEN_PROJECTION, wy + (dy / norm) * KENSEN_PROJECTION), "projetado", None
    return None, None, "sem_antebraco_observado"


def measure_collision(
    strike_type: Optional[str],
    attacker: Pose,
    defender: Pose,
    kensen: Optional[Tuple[float, float]] = None,
) -> Collision:
    """Contato do shinai com a zona do golpe no oponente (``TargetImpactEvaluator``)."""
    st = normalize_strike_type(strike_type)
    if st is None:
        return Collision(None, "tipo_indeterminado")
    if not attacker:
        return Collision(None, "sem_pose_atacante")
    if not defender:
        return Collision(None, "sem_oponente")
    atk_hip = _first(attacker, "RIGHT_HIP", "LEFT_HIP")
    def_hip = _first(defender, "RIGHT_HIP", "LEFT_HIP")
    if atk_hip is None or def_hip is None:
        return Collision(None, "sem_quadril_observado")
    def_x = float(def_hip["x"])
    raw_maai = abs(float(atk_hip["x"]) - def_x)
    maai = round(raw_maai, 3)  # o legado compara o valor bruto e repassa o arredondado
    if raw_maai > KU_TOTSU_HIP_DISTANCE:
        return Collision(0.15, None, True, maai)

    tip, source, reason = _kensen(attacker, kensen)
    if tip is None:
        return Collision(None, reason, None, maai)
    tip_x, tip_y = tip

    zone = TargetImpactEvaluator.TARGET_REGIONS[st]
    y_min, y_max = zone["y_range"]
    x_tol = zone["x_tolerance"]
    if st in ("MEN", "TSUKI"):
        ref = _pt(defender, "NOSE")
        if ref is None:
            return Collision(None, "sem_nariz_oponente", None, maai, source, tip)
        ref_x, ref_y = float(ref["x"]), float(ref["y"])
        delta_x, delta_y = abs(tip_x - ref_x), tip_y - ref_y
        if st == "MEN":
            dist = math.hypot(delta_x, delta_y - ((y_min + y_max) / 2.0))
            raw = max(0.0, 1.0 - (dist / (x_tol * 1.5)))
        else:
            dist = math.hypot(delta_x, tip_y - (ref_y + 0.06))
            raw = max(0.0, 1.0 - (dist / 0.12))
    elif st == "KOTE":
        ref = _first(defender, "RIGHT_WRIST", "LEFT_WRIST")
        if ref is None:
            return Collision(None, "sem_pulso_oponente", None, maai, source, tip)
        ref_x, ref_y = float(ref["x"]), float(ref["y"])
        raw = max(0.0, 1.0 - (math.hypot(tip_x - ref_x, tip_y - ref_y) / 0.18))
    else:  # DO: mesmo quadril para x e y (o legado mistura o nariz quando falta o direito)
        ref_x, ref_y = def_x, float(def_hip["y"])
        raw = max(0.0, 1.0 - (math.hypot(abs(tip_x - ref_x), tip_y - ref_y) / 0.22))
    score = round(float(np.clip(raw, 0.0, 1.0)), 3)
    return Collision(score, None, False, maai, source, tip, (ref_x, ref_y))


# --- Hasuji (M1) ------------------------------------------------------------------------------

def measure_hasuji() -> Measurement:
    """Sem medida do fio da lâmina: o Hasuji não é medido (pilar opcional no veredito)."""
    return Measurement(None, "sem_medida_do_fio")


HASUJI_TABLE = HasujiEvaluator.HASUJI_TARGET_ANGLES  # documentação: plano do corte por golpe


# --- Seme (M7) --------------------------------------------------------------------------------

@dataclass(frozen=True)
class Seme:
    score: Optional[float]
    status: Optional[str] = None
    reason: Optional[str] = None
    displacement: Optional[float] = None
    avg_tilt_deg: Optional[float] = None
    approximation: bool = True

    @property
    def measured(self) -> bool:
        return self.score is not None

    @property
    def is_present(self) -> Optional[bool]:
        return None if self.score is None else self.score >= 0.60


def _tilt(lm: Pose) -> Optional[float]:
    for sh_key, hp_key in (("RIGHT_SHOULDER", "RIGHT_HIP"), ("LEFT_SHOULDER", "LEFT_HIP")):
        sh, hp = _pt(lm, sh_key), _pt(lm, hp_key)
        if sh is not None and hp is not None:
            return math.degrees(abs(math.atan2(float(sh["x"]) - float(hp["x"]), -(float(sh["y"]) - float(hp["y"])))))
    return None


def measure_seme(
    attacker_history: Sequence[Pose],
    defender_history: Optional[Sequence[Pose]],
    impact_frame: int,
    timing: Timing,
) -> Seme:
    """Avanço do quadril em direção ao oponente antes do impacto (``SemeDetector``)."""
    if impact_frame < timing.frames(SEME_MIN_IMPACT) or not attacker_history:
        return Seme(None, reason="historico_curto")
    start = max(0, impact_frame - timing.frames(SEME_WINDOW))
    end = max(1, impact_frame - timing.frames(SEME_GAP))
    frames = [attacker_history[f] for f in range(start, end) if f < len(attacker_history)]
    xs = [x for x in (_hip_mid_x(lm) for lm in frames) if x is not None]
    if len(xs) < SEME_MIN_SAMPLES:
        return Seme(None, reason="quadris_insuficientes")
    opp = defender_history[impact_frame] if defender_history and impact_frame < len(defender_history) else None
    opp_x = _hip_mid_x(opp)
    if opp_x is None:
        return Seme(None, reason="sem_quadris_oponente")

    initial_x = xs[0]
    delta_x = xs[-1] - initial_x
    towards = (delta_x > SEME_DISPLACEMENT and opp_x > initial_x) or (delta_x < -SEME_DISPLACEMENT and opp_x < initial_x)
    away = (delta_x < -SEME_DISPLACEMENT and opp_x > initial_x) or (delta_x > SEME_DISPLACEMENT and opp_x < initial_x)
    tilts = [t for t in (_tilt(lm) for lm in frames) if t is not None]
    avg_tilt = float(np.mean(tilts)) if tilts else None

    if towards:
        if avg_tilt is None:
            return Seme(None, reason="sem_coluna_observada", displacement=delta_x)
        if avg_tilt <= SEME_TILT_OK:
            score, status = 0.90, "SEME_FORTE"
        else:
            score, status = 0.75, "SEME_MODERADO"
    elif away:
        score, status = 0.40, "SEM_SEME_RECUO"
    else:
        score, status = 0.65, "SEME_ESTATICO"
    return Seme(score, status, None, delta_x, avg_tilt)


# --- Contra-ataque (M8) -----------------------------------------------------------------------

@dataclass(frozen=True)
class Counterattack:
    is_counterattack: Optional[bool]        # None: não determinado
    waza_type: Optional[str] = None         # DEBANA_WAZA, KAESHI_OU_NUKI_WAZA ou DIRECT_ATTACK
    reason: Optional[str] = None
    opponent_max_velocity: Optional[float] = None


def measure_counterattack(
    defender_history: Optional[Sequence[Pose]],
    impact_frame: int,
    timing: Timing,
) -> Counterattack:
    """O oponente atacou antes, na janela anterior ao impacto? (``CounterattackDetector``)."""
    if not defender_history:
        return Counterattack(None, reason="sem_oponente")
    if impact_frame < timing.frames(COUNTER_MIN_IMPACT):
        return Counterattack(None, reason="historico_curto")
    start = max(0, impact_frame - timing.frames(COUNTER_WINDOW))
    elevations: List[float] = []
    velocities: List[float] = []
    for f in range(start, impact_frame):
        if f >= len(defender_history):
            break
        w = _pt(defender_history[f], "RIGHT_WRIST")
        if w is None:
            continue
        elevations.append(float(w["y"]))
        prev = _pt(defender_history[f - 1], "RIGHT_WRIST") if f > start else None
        if prev is not None:
            velocities.append(math.hypot(float(w["x"]) - float(prev["x"]), float(w["y"]) - float(prev["y"])))
    if not velocities or len(elevations) < COUNTER_MIN_ELEVATIONS:
        return Counterattack(None, reason="pulso_oponente_insuficiente")

    max_vel = float(np.max(velocities))
    # A segunda condição do legado é redundante (elevations[0] <= max): mantida por paridade.
    rising = (max(elevations) - min(elevations)) > COUNTER_ELEVATION or (elevations[0] - min(elevations)) > COUNTER_ELEVATION
    if max_vel > timing.displacement(COUNTER_VELOCITY) and rising:
        peak = int(np.argmax(velocities))
        waza = "DEBANA_WAZA" if peak > len(velocities) - timing.frames(COUNTER_DEBANA_TAIL) else "KAESHI_OU_NUKI_WAZA"
        return Counterattack(True, waza, None, max_vel)
    return Counterattack(False, "DIRECT_ATTACK", None, max_vel)


# --- Action Spotting com Maai (M9) ------------------------------------------------------------

def check_action_with_maai(
    attacker_history: Sequence[Pose],
    impact_frame: int,
    timing: Timing,
    maai_2d: Optional[float],
) -> ActionCheck:
    """Regra do ``TemporalActionSpotter`` como o motor multimodal a chama: janela de ±15 frames
    (30 fps) em volta do impacto, com a supressão por Tsubazeriai quando o Maai foi medido."""
    half = timing.frames(ACTION_HALF_WINDOW)
    window = list(attacker_history[max(0, impact_frame - half):min(len(attacker_history), impact_frame + half)])
    action = check_action(window, timing)
    if action.rule != "INSUFFICIENT_FRAMES" and not any(
        _first(prev, "RIGHT_WRIST", "LEFT_WRIST") is not None and _first(cur, "RIGHT_WRIST", "LEFT_WRIST") is not None
        for prev, cur in zip(window, window[1:])
    ):
        # Sem nenhum par de pulsos observados, o legado conclui "guarda parada" e suprime.
        return ActionCheck("SEM_PULSO_OBSERVADO", 0.0, False)
    if (
        action.rule != "INSUFFICIENT_FRAMES"
        and maai_2d is not None
        and maai_2d < TSUBAZERIAI_MAAI
        and action.max_wrist_velocity < timing.displacement(TSUBAZERIAI_VELOCITY)
    ):
        return ActionCheck("TSUBAZERIAI", action.max_wrist_velocity, True)
    return action


# --- Câmera (C1–C4) ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CameraAngle:
    angle_deg: Optional[float]
    category: Optional[str] = None          # FRONTAL, OBLIQUO ou LATERAL
    reason: Optional[str] = None
    method: Optional[str] = None            # "par" (dois lutadores) ou "solo" (largura dos ombros)
    approximation: bool = True              # heurística não calibrada (C3)

    @property
    def measured(self) -> bool:
        return self.angle_deg is not None


def _category(angle: float) -> str:
    if angle < 30.0:
        return "FRONTAL"
    if angle <= 60.0:
        return "OBLIQUO"
    return "LATERAL"


def _torso(lm: Pose) -> Optional[float]:
    sh = _both(lm, "RIGHT_SHOULDER", "LEFT_SHOULDER")
    hp = _both(lm, "RIGHT_HIP", "LEFT_HIP")
    if sh is None or hp is None:
        return None
    sy = (float(sh[0]["y"]) + float(sh[1]["y"])) / 2.0
    hy = (float(hp[0]["y"]) + float(hp[1]["y"])) / 2.0
    return abs(hy - sy)


def measure_camera_angle(attacker: Pose, defender: Pose) -> CameraAngle:
    """Ângulo do ponto de vista (``CombatVectorEstimator``), sem valores padrão."""
    if attacker and defender:
        ax, sx = _hip_mid_x(attacker), _hip_mid_x(defender)
        ta, ts = _torso(attacker), _torso(defender)
        if ax is None or sx is None or ta is None or ts is None:
            return CameraAngle(None, reason="sem_ombros_e_quadris_observados")
        if ta == 0 or ts == 0:
            return CameraAngle(None, reason="tronco_degenerado")
        dx = abs(sx - ax)
        ratio = max(ta, ts) / max(0.01, min(ta, ts))
        dz = (ratio - 1.0) * 1.5
        hyp = math.hypot(dx, dz) or 0.01
        raw = float(math.degrees(math.asin(np.clip(dx / hyp, 0.0, 1.0))))
        return CameraAngle(round(raw, 1), _category(raw), None, "par")  # categoria pelo valor bruto
    solo = attacker or defender
    if not solo:
        return CameraAngle(None, reason="sem_pose")
    sh = _both(solo, "RIGHT_SHOULDER", "LEFT_SHOULDER")
    if sh is None:
        return CameraAngle(None, reason="sem_ombros_observados")
    width = abs(float(sh[0]["x"]) - float(sh[1]["x"]))
    if width > SOLO_FRONTAL_WIDTH:
        angle = 15.0
    elif width < SOLO_LATERAL_WIDTH:
        angle = 80.0
    else:
        angle = 45.0
    return CameraAngle(angle, _category(angle), None, "solo")


def measure_maai_3d(attacker: Pose, defender: Pose) -> Measurement:
    """O "Maai 3D" do legado: distância entre quadris na imagem (não há profundidade, C1).

    Mesmo arredondamento do legado (coordenadas com 4 casas, distância com 4 casas)."""
    if not attacker or not defender:
        return Measurement(None, "sem_oponente" if attacker else "sem_pose_atacante")
    a = _first(attacker, "RIGHT_HIP", "LEFT_HIP")
    d = _first(defender, "RIGHT_HIP", "LEFT_HIP")
    if a is None or d is None:
        return Measurement(None, "sem_quadril_observado")
    ax, ay = round(float(a["x"]), 4), round(float(a["y"]), 4)
    dx, dy = round(float(d["x"]), 4), round(float(d["y"]), 4)
    dist = round(math.sqrt((dx - ax) ** 2 + (dy - ay) ** 2), 4)
    return Measurement(dist, detail={"unidade": "fracao_da_imagem_2d"})


def camera_framing(angle: CameraAngle) -> Dict[str, Any]:
    """Categoria e dicas de enquadramento, sem percentuais de confiabilidade (C4)."""
    if not angle.measured:
        return {"category": None, "feedback": [], "reason": angle.reason}
    diag = CameraQualityDiagnostic.diagnose_camera_angle(angle.angle_deg)  # type: ignore[arg-type]
    return {"category": angle.category, "feedback": list(diag["diagnostic_feedback"]), "reason": None}


def measure_posture_with_camera(landmarks: Pose, angle: CameraAngle) -> Measurement:
    """Postura com compensação de perspectiva só quando o ângulo foi medido."""
    m = measure_posture(landmarks, angle.angle_deg)
    if not m.measured:
        return m
    return Measurement(m.value, detail={"camera_angle_deg": angle.angle_deg, "compensated": angle.measured})


# --- Avaliação completa -----------------------------------------------------------------------

@dataclass(frozen=True)
class MultimodalResult:
    strike_type: Optional[str]
    collision: Collision
    hasuji: Measurement
    seme: Seme
    counterattack: Counterattack
    action: ActionCheck
    camera_angle: CameraAngle
    maai_3d: Measurement
    framing: Dict[str, Any] = field(default_factory=dict)

    def pillar_inputs(self) -> Dict[str, Any]:
        """Entrada de ``kendo_rules.resolve_measured_inputs`` (``None`` = não medido)."""
        return {
            "collision_score": self.collision.score,
            "hasuji_score": self.hasuji.value,
            "seme_score": self.seme.score,
            "is_ku_totsu": bool(self.collision.is_ku_totsu),
        }


def evaluate_multimodal(
    strike_type: Optional[str],
    attacker_history: Sequence[Pose],
    defender_history: Optional[Sequence[Pose]],
    impact_frame: int,
    fps: float,
    kensen: Optional[Tuple[float, float]] = None,
) -> MultimodalResult:
    """Avaliação multimodal de um golpe, com fps real e só pontos observados."""
    if impact_frame < 0:
        raise ValueError("impact_frame deve ser >= 0")
    timing = Timing.for_fps(fps)
    atk = attacker_history[impact_frame] if impact_frame < len(attacker_history) else None
    dfn = defender_history[impact_frame] if defender_history and impact_frame < len(defender_history) else None
    collision = measure_collision(strike_type, atk, dfn, kensen)
    angle = measure_camera_angle(atk, dfn)
    return MultimodalResult(
        strike_type=normalize_strike_type(strike_type),
        collision=collision,
        hasuji=measure_hasuji(),
        seme=measure_seme(attacker_history, defender_history, impact_frame, timing),
        counterattack=measure_counterattack(defender_history, impact_frame, timing),
        action=check_action_with_maai(attacker_history, impact_frame, timing, collision.maai_2d),
        camera_angle=angle,
        maai_3d=measure_maai_3d(atk, dfn),
        framing=camera_framing(angle),
    )
