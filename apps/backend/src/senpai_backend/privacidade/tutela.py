"""Fim da tutela do responsável (F06-07c1, #118; T7 e T9).

Quando o menor atinge a idade mínima, no próximo login ou na correção da data de nascimento pela linha de comando, o
pedido ou vínculo do responsável termina e a conta deixa de depender dele. Fica na auditoria, só com o ID.

Desde a F06-08b (#126; V7), o menor que ficou sem responsável (o responsável excluiu a conta, e a conta do menor
foi suspensa) também volta a `ativa` na maioridade, mesmo sem vínculo em aberto.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from senpai_backend import auditoria
from senpai_backend.models.dominio import Usuario
from senpai_backend.models.identidade import Responsavel

DEPENDEM_DO_RESPONSAVEL = ("pendente_responsavel", "suspensa_responsavel")


def vigente(db: Session, menor_id: uuid.UUID) -> Responsavel | None:
    """O pedido ou vínculo não encerrado do menor, travado até o fim da transação."""
    return db.scalars(
        select(Responsavel)
        .where(Responsavel.menor_id == menor_id, Responsavel.encerrado_em.is_(None))
        .with_for_update()
    ).one_or_none()


def encerrar(db: Session, usuario: Usuario, agora: datetime, ator_id: uuid.UUID | None) -> bool:
    """Encerra o vínculo vigente e libera a conta. Devolve se algo mudou."""
    pedido = vigente(db, usuario.id)
    if pedido is None and usuario.situacao not in DEPENDEM_DO_RESPONSAVEL:
        return False
    if pedido is not None:
        pedido.encerrado_em = agora
        pedido.token_sha256 = None
        pedido.expira_em = None
    if usuario.situacao in DEPENDEM_DO_RESPONSAVEL:
        usuario.situacao = "ativa"
        usuario.atualizado_em = agora
    auditoria.registrar(db, "privacidade.tutela_encerrada", ator_id=ator_id, alvo_tipo="usuario", alvo_id=usuario.id)
    return True
