"""Ponto do golpe no oponente: diferencial contra o legado (tolerância 0)."""

from __future__ import annotations

import ast
import random
from typing import Any, Optional

import pytest
from conftest import LEGACY_ROOT

from senpai_ai_engine.strikes import ImpactPoint, impact_point

PONTOS = ("NOSE", "LEFT_SHOULDER", "RIGHT_SHOULDER", "LEFT_HIP", "RIGHT_HIP", "LEFT_WRIST", "RIGHT_WRIST")


@pytest.fixture(scope="module")
def legado() -> Any:
    """Só as funções puras do arquivo: importar o módulo exigiria o OpenCV."""
    arvore = ast.parse((LEGACY_ROOT / "src/utils/strike_clip_manager.py").read_text(encoding="utf-8"))
    nomes = {"strike_label", "_lm_xy", "impact_point_from_pose"}
    arvore.body = [
        n
        for n in arvore.body
        if (isinstance(n, ast.FunctionDef) and n.name in nomes)
        or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "STRIKE_NAMES")
    ]
    espaco: dict[str, Any] = {"Any": Any, "Dict": dict, "Optional": Optional, "Tuple": tuple}
    exec(compile(arvore, "legado", "exec"), espaco)  # noqa: S102 (código do próprio repositório)
    return espaco["impact_point_from_pose"]


@pytest.mark.parametrize("golpe", ["MEN", "KOTE", "DO", "TSUKI", None])
def test_igual_ao_legado(legado: Any, golpe: str | None) -> None:
    sorte = random.Random(324)
    achados = 0
    for _ in range(500):
        pose = {n: {"x": sorte.random(), "y": sorte.random()} for n in PONTOS if sorte.random() > 0.15}
        esperado = legado(golpe, pose)
        ponto = impact_point(golpe, pose)
        if esperado is None:
            assert ponto is None
        else:
            achados += 1
            assert ponto == ImpactPoint(esperado["x"], esperado["y"], esperado["raio"])
    assert (achados > 100) == (golpe is not None)


def test_sem_oponente_ou_fora_da_imagem() -> None:
    assert impact_point("MEN", None) is None
    assert impact_point("MEN", {"NOSE": {"x": 0.5, "y": 0.01}}) is None
    assert impact_point("KOTE", {"LEFT_WRIST": {"x": 0.2, "y": 0.3}}) == ImpactPoint(0.2, 0.3, None)
