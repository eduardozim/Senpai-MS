"""Marcação de dado pessoal nos registros do legado (F05-04, #94; decisões G3 e J5).

Regra conservadora: o registro é pessoal se tiver, em qualquer nível, um campo pessoal preenchido, ou se a posição
tiver uma chave de mapa que não seja nome de campo nem ID gerado (nomes de vídeo, IDs do YouTube, nomes de pessoas).
As listas seguem as do inventário (`tools/legacy/inventory_json.py`), revisadas à mão.
"""

from __future__ import annotations

import re
from typing import Any

PERSONAL_NAME_FIELDS = frozenset({"reviewer_dan_name", "display_name"})
FREE_TEXT_FIELDS = frozenset({"curator_notes", "notes", "observacoes", "description", "motivo", "claim"})
PERSON_REFERENCE_FIELDS = frozenset({"kenshi", "kenshi_id", "aka", "shiro"})
FILE_REFERENCE_FIELDS = frozenset(
    {"video_name", "video_url", "clip_path", "video_source", "video_identifier", "pasta", "url"}
)
PERSONAL_FIELDS = PERSONAL_NAME_FIELDS | FREE_TEXT_FIELDS | PERSON_REFERENCE_FIELDS | FILE_REFERENCE_FIELDS

FIELD_NAME = re.compile(r"^[a-z_][a-z0-9_]*$")
GENERATED_ID = re.compile(r"^[a-z]+_[0-9a-f]{8,}$")


def _filled(value: Any) -> bool:
    return value not in (None, "", [], {})


def _personal_value(value: Any) -> bool:
    if isinstance(value, dict):
        return any((k in PERSONAL_FIELDS and _filled(v)) or _personal_value(v) for k, v in value.items())
    if isinstance(value, list):
        return any(_personal_value(v) for v in value)
    return False


def _personal_position(posicao: str) -> bool:
    if posicao == "$":
        return False
    segments = [s.replace("~1", "/").replace("~0", "~") for s in posicao.split("/")[1:]]
    return any(not s.isdigit() and not FIELD_NAME.match(s) and not GENERATED_ID.match(s) for s in segments)


def has_personal_data(conteudo: Any, posicao: str) -> bool:
    return _personal_value(conteudo) or _personal_position(posicao)
