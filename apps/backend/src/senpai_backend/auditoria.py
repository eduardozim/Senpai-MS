"""Gravação da trilha de auditoria (`app.auditoria`), sem conteúdo privado (PR-04).

O INSERT vai sem `RETURNING`: com o RLS (F06-04, #110), uma linha sem dojo, ou de outro dojo, não passaria na
política de leitura da auditoria, e o PostgreSQL recusaria o `RETURNING`. Por isso o ID vem pronto daqui (sem ele,
o SQLAlchemy pede a chave gerada com `RETURNING`). Antes, as pendências da sessão são gravadas, para as chaves
estrangeiras (ator, dojo) já existirem.
"""

from __future__ import annotations

import uuid

from sqlalchemy import insert
from sqlalchemy.orm import Session

from senpai_backend.models.dominio import Auditoria


def registrar(
    db: Session,
    acao: str,
    *,
    ator_id: uuid.UUID | None,
    alvo_tipo: str | None,
    alvo_id: uuid.UUID | None,
    dojo_id: uuid.UUID | None = None,
) -> None:
    db.flush()
    db.connection().execute(
        insert(Auditoria.__table__).values(  # type: ignore[arg-type]
            id=uuid.uuid4(), dojo_id=dojo_id, ator_id=ator_id, acao=acao, alvo_tipo=alvo_tipo, alvo_id=alvo_id
        )
    )
