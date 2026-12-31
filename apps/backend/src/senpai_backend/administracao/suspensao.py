"""Suspensão e reativação de contas (F06-08b, #126; decisões V2 a V7), para a API e a linha de comando.

- **Suspender:** só conta `ativa`. A conta passa a `suspensa`, a suspensão fica em `suspensao` com o motivo (lista
  fechada), todas as sessões terminam e os celulares confiáveis são removidos (#287). Dados, compartilhamentos e tarefas na fila ficam como estão (V5).
- **Reativar:** conta `suspensa` volta a `ativa` e a suspensão aberta recebe quem reativou e quando. Pela linha de
  comando, também o menor `suspensa_responsavel` que não tem mais responsável (o responsável excluiu a conta, V7);
  com um responsável vigente, quem decide é ele.
- **Auditoria:** `plataforma.conta_suspensa` e `plataforma.conta_reativada`, só com IDs. `ator_id` nulo quer dizer
  linha de comando.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from senpai_backend import auditoria
from senpai_backend.administracao.erros import ErroAdministracao
from senpai_backend.identidade import celulares, navegador
from senpai_backend.models.dominio import Usuario
from senpai_backend.models.identidade import SessaoUsuario, Suspensao
from senpai_backend.privacidade import tutela


def suspender(db: Session, usuario: Usuario, motivo: str, ator_id: uuid.UUID | None, agora: datetime) -> None:
    if usuario.situacao != "ativa":
        raise ErroAdministracao("situacao-incompativel")
    usuario.situacao = "suspensa"
    usuario.atualizado_em = agora
    db.add(Suspensao(usuario_id=usuario.id, motivo=motivo, suspensa_por=ator_id, suspensa_em=agora))
    celulares.remover_todos(db, usuario.id, agora)
    navegador.encerrar_todos(db, usuario.id, agora)
    db.execute(
        update(SessaoUsuario)
        .where(SessaoUsuario.usuario_id == usuario.id, SessaoUsuario.revogada_em.is_(None))
        .values(revogada_em=agora)
    )
    auditoria.registrar(db, "plataforma.conta_suspensa", ator_id=ator_id, alvo_tipo="usuario", alvo_id=usuario.id)


def reativar(
    db: Session, usuario: Usuario, ator_id: uuid.UUID | None, agora: datetime, *, sem_responsavel: bool = False
) -> None:
    if usuario.situacao == "suspensa":
        aberta = db.scalars(
            select(Suspensao)
            .where(Suspensao.usuario_id == usuario.id, Suspensao.reativada_em.is_(None))
            .with_for_update()
        ).one_or_none()
        if aberta is not None:
            aberta.reativada_por = ator_id
            # Relógios diferentes (API e linha de comando) não deixam a reativação antes da suspensão.
            aberta.reativada_em = max(agora, aberta.suspensa_em)
    elif not (
        sem_responsavel and usuario.situacao == "suspensa_responsavel" and tutela.vigente(db, usuario.id) is None
    ):
        raise ErroAdministracao("situacao-incompativel")
    usuario.situacao = "ativa"
    usuario.atualizado_em = agora
    auditoria.registrar(db, "plataforma.conta_reativada", ator_id=ator_id, alvo_tipo="usuario", alvo_id=usuario.id)
