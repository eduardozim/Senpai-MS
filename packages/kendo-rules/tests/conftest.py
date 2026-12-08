"""Fixtures compartilhadas.

Os testes marcados ``legacy`` importam o código do app Streamlit congelado
(legacy/streamlit) como oráculo. Eles só leem: nenhum teste grava arquivos do legado.
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
LEGACY_ROOT = REPO_ROOT / "legacy" / "streamlit"
LEGACY_PROFILES_FILE = LEGACY_ROOT / "config" / "calibration_profiles.json"


@pytest.fixture(scope="session")
def legacy_modules():
    """Importa calibrator e mathematical_calibrator do legado, ou pula se indisponível."""
    if not LEGACY_ROOT.is_dir():
        pytest.skip("legacy/streamlit não encontrado")
    if str(LEGACY_ROOT) not in sys.path:
        sys.path.insert(0, str(LEGACY_ROOT))
    try:
        from src.engine import calibrator, mathematical_calibrator  # type: ignore[import-not-found]
    except ImportError as exc:  # pragma: no cover - depende do ambiente
        pytest.skip(f"dependências do legado ausentes: {exc}")
    return calibrator, mathematical_calibrator


@pytest.fixture(scope="session")
def real_profiles() -> dict:
    """Perfis reais do legado (somente leitura)."""
    with LEGACY_PROFILES_FILE.open(encoding="utf-8") as fh:
        return json.load(fh)


@pytest.fixture()
def profiles_copy(real_profiles) -> dict:
    return copy.deepcopy(real_profiles)
