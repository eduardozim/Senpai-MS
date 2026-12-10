"""Governança de perfis de calibração (issue #17, B8, aprovada em 2026-12-08).

No legado, o otimizador grava novos pesos, limiares e Platt direto no arquivo de perfis.
Aqui o otimizador (ou qualquer pessoa) apenas PROPÕE; um perfil só muda com aprovação
humana registrada, que gera uma nova versão imutável. Persistência fica no backend.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

WEIGHT_KEYS = ("target_impact", "fumikomi_sync", "posture", "zanshin")
WEIGHT_SUM_TOLERANCE = 0.01


class ProfileGovernanceError(ValueError):
    """Proposta inválida ou aprovação recusada."""


@dataclass(frozen=True)
class ProfileVersion:
    key: str
    version: int
    config: Mapping[str, Any]
    source: str
    approved_by: str
    approved_at: str
    rationale: str = ""


@dataclass(frozen=True)
class ProfileProposal:
    key: str
    base_version: int
    config: Mapping[str, Any]
    source: str
    rationale: str
    metrics: Mapping[str, Any] = field(default_factory=dict)


def _check_unit(name: str, value: Any) -> None:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0.0 <= float(value) <= 1.0:
        raise ProfileGovernanceError(f"{name} deve estar em [0, 1]: {value!r}")


def _check_weights(name: str, weights: Mapping[str, Any]) -> None:
    missing = [k for k in WEIGHT_KEYS if k not in weights]
    if missing:
        raise ProfileGovernanceError(f"{name}: pesos ausentes {missing}")
    for k in WEIGHT_KEYS:
        _check_unit(f"{name}.{k}", weights[k])
    total = sum(float(weights[k]) for k in WEIGHT_KEYS)
    if abs(total - 1.0) > WEIGHT_SUM_TOLERANCE:
        raise ProfileGovernanceError(f"{name}: pesos somam {total:.3f}, esperado 1")


def validate_profile(config: Mapping[str, Any]) -> None:
    """Confere faixas e somas de um perfil antes de propor."""
    _check_unit("min_total_score", config.get("min_total_score"))
    _check_weights("weights", config.get("weights", {}))
    for strike, weights in config.get("weights_by_strike_type", {}).items():
        _check_weights(f"weights_by_strike_type.{strike}", weights)
    for pillar, value in config.get("sub_thresholds", {}).items():
        _check_unit(f"sub_thresholds.{pillar}", value)
    if "ku_totsu_maai_3d" in config:
        _check_unit("ku_totsu_maai_3d", config["ku_totsu_maai_3d"])


def diff_configs(old: Mapping[str, Any], new: Mapping[str, Any], prefix: str = "") -> dict[str, tuple[Any, Any]]:
    """Diferenças campo a campo, para o revisor ver o que muda."""
    changes: dict[str, tuple[Any, Any]] = {}
    for key in sorted(set(old) | set(new)):
        path = f"{prefix}{key}"
        a, b = old.get(key), new.get(key)
        if isinstance(a, Mapping) and isinstance(b, Mapping):
            changes.update(diff_configs(a, b, prefix=f"{path}."))
        elif a != b:
            changes[path] = (a, b)
    return changes


def propose(
    current: ProfileVersion,
    config: Mapping[str, Any],
    source: str,
    rationale: str,
    metrics: Mapping[str, Any] | None = None,
) -> ProfileProposal:
    """Cria uma proposta (não altera nada). Lança erro se o perfil for inválido ou idêntico."""
    validate_profile(config)
    if not diff_configs(current.config, config):
        raise ProfileGovernanceError("proposta idêntica à versão atual")
    return ProfileProposal(current.key, current.version, copy.deepcopy(dict(config)), source, rationale, dict(metrics or {}))


def approve(proposal: ProfileProposal, current: ProfileVersion, approved_by: str, approved_at: str) -> ProfileVersion:
    """Aprova uma proposta e devolve a nova versão. Exige aprovador e versão-base atual."""
    if not approved_by or not approved_by.strip():
        raise ProfileGovernanceError("aprovação exige a identificação de quem aprova")
    if proposal.key != current.key:
        raise ProfileGovernanceError(f"proposta é do perfil {proposal.key!r}, não de {current.key!r}")
    if proposal.base_version != current.version:
        raise ProfileGovernanceError(
            f"proposta feita sobre a versão {proposal.base_version}, mas a atual é {current.version}"
        )
    return ProfileVersion(
        key=current.key,
        version=current.version + 1,
        config=copy.deepcopy(dict(proposal.config)),
        source=proposal.source,
        approved_by=approved_by.strip(),
        approved_at=approved_at,
        rationale=proposal.rationale,
    )
