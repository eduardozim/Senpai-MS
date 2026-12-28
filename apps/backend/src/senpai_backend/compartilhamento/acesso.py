"""Conferência da leitura compartilhada (F06-07a, #116; T1 e T2).

- **Titular:** sempre lê o que é seu.
- **Destinatário:** lê só com o compartilhamento vigente, conferido a cada requisição. O acesso acaba na revogação e
  também quando termina o vínculo de kendoca do titular ou o de professor ou gestor do destinatário.
  Sem a permissão `ver_analises` no perfil (#281, etapa 4b), não lê, mas o compartilhamento continua guardado.
- **Escopo:** `analises` cobre sessões, análises, eventos, revisões e histórico; `videos`, a URL de leitura do vídeo.
- **Auditoria:** toda leitura pelo compartilhamento gera `compartilhamento.lido`, com o alvo; a negação, `acesso.negado`.
"""

from __future__ import annotations

import uuid
from typing import Literal

from sqlalchemy import exists, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.expression import Exists

from senpai_backend.dojos.servico import Acesso, Dojos
from senpai_backend.models.dominio import Compartilhamento, VinculoDojo

LEEM = frozenset({"professor", "gestor"})
Escopo = Literal["analises", "videos"]


def _ativo(usuario_id: uuid.UUID, dojo_id: uuid.UUID, papeis: frozenset[str]) -> Exists:
    return exists().where(
        VinculoDojo.usuario_id == usuario_id,
        VinculoDojo.dojo_id == dojo_id,
        VinculoDojo.papel.in_(sorted(papeis)),
        VinculoDojo.situacao == "ativo",
    )


def vigente(
    db: Session, dojo_id: uuid.UUID, titular_id: uuid.UUID, destinatario_id: uuid.UUID
) -> Compartilhamento | None:
    """O compartilhamento vigente entre os dois, se os vínculos que o sustentam continuam ativos."""
    return db.scalars(
        select(Compartilhamento).where(
            Compartilhamento.dojo_id == dojo_id,
            Compartilhamento.titular_id == titular_id,
            Compartilhamento.destinatario_id == destinatario_id,
            Compartilhamento.revogado_em.is_(None),
            _ativo(titular_id, dojo_id, frozenset({"kendoca"})),
            _ativo(destinatario_id, dojo_id, LEEM),
        )
    ).first()


def conferir(
    db: Session,
    dojos: Dojos,
    acesso: Acesso,
    titular_id: uuid.UUID | None,
    escopo: Escopo,
    alvo_tipo: str,
    alvo_id: uuid.UUID,
    *,
    auditar: bool = True,
) -> None:
    """Deixa passar o titular e quem tem o compartilhamento vigente no escopo; nega o resto com `sem-permissao`.

    Sem titular (sessão sem autor), ninguém lê por aqui.
    """
    eu = dojos.usuario_id
    if titular_id == eu:
        return
    compartilhamento = None
    if titular_id is not None and dojos.papeis_com(acesso.papeis & LEEM, "ver_analises"):
        compartilhamento = vigente(db, acesso.dojo.id, titular_id, eu)
    if compartilhamento is None or (escopo == "videos" and not compartilhamento.videos):
        raise dojos.negar("sem-permissao", acesso.dojo.id, alvo_tipo, alvo_id)
    if auditar:
        dojos.auditar("compartilhamento.lido", acesso.dojo.id, alvo_tipo, alvo_id)
