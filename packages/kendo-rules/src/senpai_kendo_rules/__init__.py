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
from .governance import (
    ProfileGovernanceError,
    ProfileProposal,
    ProfileVersion,
    approve,
    diff_configs,
    propose,
    validate_profile,
)
from .monitoring import summarize_ku_totsu
from .platt import PlattParams, platt_for_profile, predict_proba
from .post_rules import (
    KU_TOTSU_MAAI_3D_THRESHOLD,
    PILLAR_DEFAULTS,
    PROFILE_KU_TOTSU_KEY,
    MeasuredPillarInputs,
    PillarInputs,
    apply_post_rules,
    ku_totsu_threshold,
    resolve_measured_inputs,
    resolve_pillar_inputs,
)
from .profiles import FALLBACK_PROFILES, normalize_custom_weights, select_profile
from .verdict import (
    INCONCLUSIVO,
    INVALIDO,
    OPTIONAL_PILLARS,
    REQUIRED_PILLARS,
    VALIDO,
    evaluate_measured_strike,
)

__version__ = "0.3.0"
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
    "INCONCLUSIVO",
    "INVALIDO",
    "KU_TOTSU_MAAI_3D_THRESHOLD",
    "LENIENT_ELIMINATORY_PILLARS",
    "OPTIONAL_PILLARS",
    "PILLAR_DEFAULTS",
    "PROFILE_KU_TOTSU_KEY",
    "REQUIRED_PILLARS",
    "RULES_SOURCE",
    "VALIDO",
    "MeasuredPillarInputs",
    "PillarInputs",
    "PlattParams",
    "ProfileGovernanceError",
    "ProfileProposal",
    "ProfileVersion",
    "apply_post_rules",
    "approve",
    "decide_strike",
    "diff_configs",
    "evaluate_measured_strike",
    "evaluate_strike",
    "ku_totsu_threshold",
    "normalize_custom_weights",
    "platt_for_profile",
    "predict_proba",
    "propose",
    "resolve_measured_inputs",
    "resolve_pillar_inputs",
    "resolve_weights",
    "select_profile",
    "summarize_ku_totsu",
    "validate_profile",
]
