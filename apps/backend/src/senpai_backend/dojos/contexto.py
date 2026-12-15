"""Contexto do RLS por transação (F06-04, #110; decisão Q3).

A API declara o usuário autenticado e o dojo da operação com `set_config(..., true)`, que vale só até o fim da
transação. O contexto fica em `Session.info` e é declarado de novo no começo de cada transação (evento
`after_begin`): o serviço de identidade faz commit no meio da requisição para gravar falhas.

As políticas usam `app.usuario_atual()` e `app.dojo_atual()`. Sem contexto, nenhuma linha de dojo aparece.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Connection, event, text
from sqlalchemy.orm import Session, SessionTransaction, sessionmaker

CHAVE = "senpai.rls"
_DECLARAR = text("SELECT set_config('senpai.usuario_id', :usuario, true), set_config('senpai.dojo_id', :dojo, true)")


def instalar(fabrica: sessionmaker[Session]) -> None:
    """Liga a declaração automática do contexto nas sessões dessa fábrica."""
    event.listen(fabrica, "after_begin", _ao_iniciar)


def _parametros(contexto: dict[str, uuid.UUID | None]) -> dict[str, Any]:
    return {nome: "" if valor is None else str(valor) for nome, valor in contexto.items()}


def _ao_iniciar(session: Session, _transacao: SessionTransaction, conexao: Connection) -> None:
    contexto = session.info.get(CHAVE)
    if contexto is not None:
        conexao.execute(_DECLARAR, _parametros(contexto))


def _declarar(db: Session, **valores: uuid.UUID | None) -> None:
    contexto: dict[str, uuid.UUID | None] = db.info.setdefault(CHAVE, {"usuario": None, "dojo": None})
    contexto.update(valores)
    db.execute(_DECLARAR, _parametros(contexto))


def declarar_usuario(db: Session, usuario_id: uuid.UUID) -> None:
    _declarar(db, usuario=usuario_id)


def declarar_dojo(db: Session, dojo_id: uuid.UUID | None) -> None:
    _declarar(db, dojo=dojo_id)
