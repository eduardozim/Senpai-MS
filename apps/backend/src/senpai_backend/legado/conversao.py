"""Conversões dos valores do legado para as colunas tipadas (F05-04, #94).

- **Datas (L4):** ISO sem fuso é lido como America/Sao_Paulo; ISO com fuso fica como está; o instante compacto
  `AAAAMMDDTHHMMSS` (L6) também é lido como America/Sao_Paulo.
- **Instante no vídeo (L5):** `MM:SS.mmm` vira milissegundos.
- **Estrito (J3):** valor fora do esperado levanta `ConversaoError`, e o registro é rejeitado. As mensagens nunca
  contêm o valor: só o campo e o problema.
"""

from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

LEGACY_TZ = ZoneInfo("America/Sao_Paulo")
_COMPACT = re.compile(r"^\d{8}T\d{6}$")
_VIDEO_TIME = re.compile(r"^(\d{1,3}):([0-5]\d)\.(\d{3})$")


class ConversaoError(ValueError):
    """Valor que não converte. A mensagem cita o campo, nunca o valor."""


def instante(campo: str, valor: Any) -> datetime | None:
    if valor is None:
        return None
    if not isinstance(valor, str):
        raise ConversaoError(f"{campo}: data não é texto")
    if _COMPACT.match(valor):
        return datetime.strptime(valor, "%Y%m%dT%H%M%S").replace(tzinfo=LEGACY_TZ)
    try:
        parsed = datetime.fromisoformat(valor)
    except ValueError:
        raise ConversaoError(f"{campo}: data em formato não reconhecido") from None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=LEGACY_TZ)


def instante_video_ms(campo: str, valor: Any) -> int | None:
    if valor is None:
        return None
    match = _VIDEO_TIME.match(valor) if isinstance(valor, str) else None
    if match is None:
        raise ConversaoError(f"{campo}: instante no vídeo fora do formato MM:SS.mmm")
    minutos, segundos, ms = (int(g) for g in match.groups())
    return (minutos * 60 + segundos) * 1000 + ms


def decimal(campo: str, valor: Any) -> Decimal | None:
    if valor is None:
        return None
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ConversaoError(f"{campo}: não é número")
    return Decimal(str(valor))


def inteiro(campo: str, valor: Any) -> int | None:
    if valor is None:
        return None
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise ConversaoError(f"{campo}: não é inteiro")
    return valor


def booleano(campo: str, valor: Any) -> bool | None:
    if valor is None or isinstance(valor, bool):
        return valor
    raise ConversaoError(f"{campo}: não é booleano")


def texto(campo: str, valor: Any) -> str | None:
    if valor is None or isinstance(valor, str):
        return valor
    raise ConversaoError(f"{campo}: não é texto")


def texto_obrigatorio(campo: str, valor: Any) -> str:
    if isinstance(valor, str) and valor:
        return valor
    raise ConversaoError(f"{campo}: ausente ou vazio")
