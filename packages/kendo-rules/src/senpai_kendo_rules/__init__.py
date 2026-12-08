"""Regras de Kendo do SenpAI.

Python puro, sem I/O e sem dependências externas. Todo comportamento aqui é
portado do legado ``legacy/streamlit`` (tag ``v0.4.2.0-legacy``) sem alteração
de regra; a equivalência é verificada por testes diferenciais. Ver RULES.md.
"""

from .decision import (
    DEFAULT_ELIMINATORY_PILLARS,
    DEFAULT_GLOBAL_WEIGHTS,
    DEFAULT_MIN_TOTAL_SCORE,
    DEFAULT_SUB_THRESHOLDS,
    DEFAULT_WEIGHTS_BY_STRIKE_TYPE,
    FAILURE_CODES,
    FIK_STRICT_ELIMINATORY_PILLARS,
    HASUJI_BLEND,
    LENIENT_ELIMINATORY_PILLARS,
    decide_strike,
    resolve_weights,
)
from .evaluation import evaluate_strike
from .platt import PlattParams, platt_for_profile, predict_proba
from .post_rules import (
    KU_TOTSU_MAAI_3D_THRESHOLD,
    PILLAR_DEFAULTS,
    PillarInputs,
    apply_post_rules,
    resolve_pillar_inputs,
)
from .profiles import FALLBACK_PROFILES, normalize_custom_weights, select_profile

__version__ = "0.1.0"
RULES_SOURCE = "legacy/streamlit@v0.4.2.0-legacy (f05c345)"

__all__ = [
    "DEFAULT_ELIMINATORY_PILLARS",
    "DEFAULT_GLOBAL_WEIGHTS",
    "DEFAULT_MIN_TOTAL_SCORE",
    "DEFAULT_SUB_THRESHOLDS",
    "DEFAULT_WEIGHTS_BY_STRIKE_TYPE",
    "FAILURE_CODES",
    "FALLBACK_PROFILES",
    "FIK_STRICT_ELIMINATORY_PILLARS",
    "HASUJI_BLEND",
    "KU_TOTSU_MAAI_3D_THRESHOLD",
    "LENIENT_ELIMINATORY_PILLARS",
    "PILLAR_DEFAULTS",
    "PillarInputs",
    "PlattParams",
    "RULES_SOURCE",
    "apply_post_rules",
    "decide_strike",
    "evaluate_strike",
    "normalize_custom_weights",
    "platt_for_profile",
    "predict_proba",
    "resolve_pillar_inputs",
    "resolve_weights",
    "select_profile",
]
