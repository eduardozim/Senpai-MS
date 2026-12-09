"""Origem de cada ponto de pose (decisão de 2026-12-08, ADR 0001 e adendo).

A medição explícita usa só pontos ``OBSERVED``. Os demais existem para paridade com o legado
e para a interface mostrar o que não foi visto.
"""

from __future__ import annotations

from typing import Any

OBSERVED = "observed"          # visto pelo modelo de pose neste frame
SYNTHESIZED = "synthesized"    # inventado pelo adaptador (tornozelo, pé, pulso espelhado)
CARRIED = "carried"            # copiado do frame anterior pelo rastreador (pulso, pé)
PERSISTED = "persisted"        # pose inteira projetada durante oclusão
INTERPOLATED = "interpolated"  # pose inteira interpolada numa lacuna

ORIGINS = (OBSERVED, SYNTHESIZED, CARRIED, PERSISTED, INTERPOLATED)


def is_point(value: Any) -> bool:
    """Ponto de pose: dicionário com ``x`` e ``y`` (``SHINAI`` e ``FACING`` não são pontos)."""
    return isinstance(value, dict) and "x" in value and "y" in value
