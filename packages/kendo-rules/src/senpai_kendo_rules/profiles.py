"""Perfis de calibração: seleção, perfil de reserva e normalização de pesos customizados.

Origem: legacy/streamlit/src/engine/calibrator.py:102-192. A leitura/gravação do arquivo
de perfis fica fora deste pacote (persistência); aqui só as regras.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any

from .decision import default_weights_by_strike_type
from .platt import PlattParams

# Perfil usado quando o arquivo de perfis não existe (calibrator.py:108-118).
FALLBACK_PROFILES: dict[str, dict[str, Any]] = {
    "normal": {
        "name": "Treino Geral (Normal)",
        "min_total_score": 0.65,
        "weights": {"target_impact": 0.40, "fumikomi_sync": 0.25, "posture": 0.20, "zanshin": 0.15},
        "sub_thresholds": {"target_impact": 0.60, "fumikomi_sync": 0.50, "posture": 0.50, "zanshin": 0.45},
        "weights_by_strike_type": default_weights_by_strike_type(),
        "platt_scaling": {"a": 12.0, "b": -8.0, "is_fitted": False},
    }
}


def select_profile(profiles: Mapping[str, Mapping[str, Any]], profile_name: str) -> tuple[str, dict[str, Any]]:
    """Devolve (chave, cópia rasa do perfil). Perfil desconhecido cai em "normal" (ou vazio)."""
    if profile_name in profiles:
        return profile_name, dict(profiles[profile_name])
    return "normal", dict(profiles.get("normal", {}))


def normalize_custom_weights(
    profile: Mapping[str, Any],
    platt: PlattParams,
    min_total_score: float,
    weight_target: float,
    weight_fumikomi: float,
    weight_posture: float,
    weight_zanshin: float,
    strike_type: str | None = None,
) -> tuple[dict[str, Any], PlattParams]:
    """Ajuste fino pelos controles da interface (calibrator.py:158-192).

    Normaliza os pesos para somar 1 (resíduo de arredondamento vai para target_impact),
    arredonda o mínimo para 2 casas e recentraliza o Platt em ``min_total_score``
    (sem arredondar). Devolve um novo perfil e novos parâmetros; não altera as entradas.
    """
    total_w = weight_target + weight_fumikomi + weight_posture + weight_zanshin
    if total_w == 0:
        total_w = 1.0
    normalized = {
        "target_impact": round(weight_target / total_w, 3),
        "fumikomi_sync": round(weight_fumikomi / total_w, 3),
        "posture": round(weight_posture / total_w, 3),
        "zanshin": round(weight_zanshin / total_w, 3),
    }
    diff = round(1.0 - sum(normalized.values()), 3)
    normalized["target_impact"] = round(normalized["target_impact"] + diff, 3)

    new_profile = copy.deepcopy(dict(profile))
    new_profile["min_total_score"] = round(min_total_score, 2)
    if strike_type:
        st_clean = strike_type.upper().strip()
        if "weights_by_strike_type" not in new_profile:
            new_profile["weights_by_strike_type"] = default_weights_by_strike_type()
        new_profile["weights_by_strike_type"][st_clean] = normalized
    else:
        new_profile["weights"] = normalized
    return new_profile, platt.recentered(min_total_score)
