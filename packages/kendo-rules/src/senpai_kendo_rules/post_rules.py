"""Regras aplicadas em volta da decisão, dentro do pipeline de luta.

Origem: legacy/streamlit/src/pipeline.py:611-649 (SenpAIPipeline.process_video).
No legado esse trecho é código em linha; aqui vira função pura com os mesmos valores.

Atenção (achado de Fase 00, PR-07): os valores padrão de PILLAR_DEFAULTS geram nota
quando a medida está ausente. Isso é preservado por ora, mas fica sinalizado em
``PillarInputs.defaulted`` para que a interface possa mostrar que a nota não foi medida.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

# Valores usados pelo legado quando a avaliação multimodal não devolve a chave.
PILLAR_DEFAULTS: dict[str, float] = {
    "collision_score": 0.60,
    "hasuji_score": 0.75,
    "seme_score": 0.70,
}

# Maai 3D acima deste valor força Ku-totsu (pipeline.py:618). O comentário do legado
# cita 0.52, mas o código usa 0.55; vale o código.
KU_TOTSU_MAAI_3D_THRESHOLD = 0.55

NOTE_ACTION_SPOTTING = "Ação suprimida por Action Spotting ({cls})."
NOTE_OUT_OF_MAAI = "Fora do Maai (Sem contato com oponente / Ku-totsu)"


@dataclass(frozen=True)
class PillarInputs:
    target_score: float
    hasuji_score: float
    seme_score: float
    is_ku_totsu: bool
    is_contact_range: bool
    defaulted: tuple[str, ...] = field(default_factory=tuple)


def resolve_pillar_inputs(mm_eval: Mapping[str, Any], maai_3d: float | None) -> PillarInputs:
    """Monta as entradas de alvo/hasuji/seme/Ku-totsu a partir da avaliação multimodal."""
    defaulted = tuple(key for key in PILLAR_DEFAULTS if key not in mm_eval)
    target_score = mm_eval.get("collision_score", PILLAR_DEFAULTS["collision_score"])
    hasuji_score = mm_eval.get("hasuji_score", PILLAR_DEFAULTS["hasuji_score"])
    seme_score = mm_eval.get("seme_score", PILLAR_DEFAULTS["seme_score"])
    is_ku_totsu = mm_eval.get("is_ku_totsu", False)
    if maai_3d is not None and maai_3d > KU_TOTSU_MAAI_3D_THRESHOLD:
        is_ku_totsu = True
    return PillarInputs(
        target_score=target_score,
        hasuji_score=hasuji_score,
        seme_score=seme_score,
        is_ku_totsu=is_ku_totsu,
        is_contact_range=not is_ku_totsu,
        defaulted=defaulted,
    )


def apply_post_rules(
    evaluation: Mapping[str, Any],
    action_spotting: Mapping[str, Any],
    is_contact_range: bool,
) -> dict[str, Any]:
    """Aplica supressão por Action Spotting e invalidação por falta de contato.

    Devolve um novo dicionário (o legado altera o dicionário no lugar; o resultado é o mesmo).
    """
    result = dict(evaluation)
    if action_spotting.get("suppress_false_trigger", False):
        result["is_valid"] = False
        result["notes"] = NOTE_ACTION_SPOTTING.format(cls=action_spotting.get("predicted_class"))
    if not is_contact_range:
        result["is_valid_ippon"] = False
        result["is_valid"] = False
        result["contact_valid"] = False
        result["notes"] = NOTE_OUT_OF_MAAI
    else:
        result["contact_valid"] = True
    return result


PROFILE_KU_TOTSU_KEY = "ku_totsu_maai_3d"


def ku_totsu_threshold(profile: Mapping[str, Any] | None = None) -> float:
    """Limiar de Ku-totsu por Maai 3D do perfil (issue #13).

    Decisão de 2026-12-08: mantém 0,55 como padrão, monitora o resultado e permite
    recalibrar por perfil — mudança só pelo fluxo de aprovação de ``governance``.
    """
    if profile is None:
        return KU_TOTSU_MAAI_3D_THRESHOLD
    return float(profile.get(PROFILE_KU_TOTSU_KEY, KU_TOTSU_MAAI_3D_THRESHOLD))


@dataclass(frozen=True)
class MeasuredPillarInputs:
    """Entradas multimodais sem notas padrão: ``None`` = não medido (issue #15)."""

    target_score: float | None
    hasuji_score: float | None
    seme_score: float | None
    is_ku_totsu: bool
    is_contact_range: bool
    maai_3d: float | None = None
    ku_totsu_threshold: float = KU_TOTSU_MAAI_3D_THRESHOLD


def resolve_measured_inputs(
    mm_eval: Mapping[str, Any],
    maai_3d: float | None,
    profile: Mapping[str, Any] | None = None,
) -> MeasuredPillarInputs:
    """Como ``resolve_pillar_inputs``, mas sem inventar nota quando a medida falta.

    O limiar de Ku-totsu vem do perfil (padrão 0,55) e é devolvido junto com o Maai 3D
    medido, como evidência para monitoramento e recalibração (#13).
    """
    threshold = ku_totsu_threshold(profile)
    is_ku_totsu = bool(mm_eval.get("is_ku_totsu", False))
    if maai_3d is not None and maai_3d > threshold:
        is_ku_totsu = True
    return MeasuredPillarInputs(
        target_score=mm_eval.get("collision_score"),
        hasuji_score=mm_eval.get("hasuji_score"),
        seme_score=mm_eval.get("seme_score"),
        is_ku_totsu=is_ku_totsu,
        is_contact_range=not is_ku_totsu,
        maai_3d=maai_3d,
        ku_totsu_threshold=threshold,
    )
