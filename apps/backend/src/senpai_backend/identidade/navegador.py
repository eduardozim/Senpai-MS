"""Validade do MFA por navegador (#316; adendo MFA-3 do ADR 0010; decisões MV1 a MV7).

Depois de conferir o código, o navegador recebe um cookie só dele. Enquanto vale, um novo login nele pede só o e-mail e
a senha. O banco guarda o SHA-256 do token e a hora da confirmação.

- **Prazo:** fica em `ajuste_identidade`, em horas, e o administrador o muda. Zero pede o código sempre. A conta é
  feita no login com o prazo daquele momento, então um prazo novo vale também para o que já estava confirmado (MV4).
  Por isso o cookie dura o prazo máximo: quem decide é o servidor.
- **Fim antes do prazo:** quem revoga todas as sessões da conta também chama `encerrar_todos` (MV6).
- **Código de recuperação** não confirma o navegador: ele é para quem perdeu o autenticador.
- **App do celular:** não usa isto; ele tem o celular confiável (`celulares.py`).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from senpai_backend.identidade import tokens
from senpai_backend.models.identidade import MFA_HOURS_MAX, AjusteIdentidade, NavegadorConfirmado

DURACAO_COOKIE = timedelta(hours=MFA_HOURS_MAX)


def ajuste(db: Session, *, travar: bool = False) -> AjusteIdentidade:
    return db.get_one(AjusteIdentidade, 1, with_for_update=travar)


def confirmado(db: Session, usuario_id: uuid.UUID, token: str | None, agora: datetime) -> bool:
    """Se este navegador confirmou o código desta conta dentro do prazo atual."""
    horas = ajuste(db).validade_mfa_h
    if token is None or horas == 0:
        return False
    achado = db.scalar(
        select(NavegadorConfirmado.id).where(
            NavegadorConfirmado.token_sha256 == tokens.resumo(token),
            NavegadorConfirmado.usuario_id == usuario_id,
            NavegadorConfirmado.encerrado_em.is_(None),
            NavegadorConfirmado.confirmado_em > agora - timedelta(hours=horas),
        )
    )
    return achado is not None


def confirmar(db: Session, usuario_id: uuid.UUID, agora: datetime) -> str:
    token, resumo = tokens.novo()
    db.add(NavegadorConfirmado(usuario_id=usuario_id, token_sha256=resumo, confirmado_em=agora))
    return token


def encerrar(db: Session, usuario_id: uuid.UUID, token: str, agora: datetime) -> None:
    """A confirmação anterior do mesmo navegador, só se for desta conta."""
    db.execute(
        update(NavegadorConfirmado)
        .where(
            NavegadorConfirmado.token_sha256 == tokens.resumo(token),
            NavegadorConfirmado.usuario_id == usuario_id,
            NavegadorConfirmado.encerrado_em.is_(None),
        )
        .values(encerrado_em=agora)
    )


def encerrar_todos(db: Session, usuario_id: uuid.UUID, agora: datetime) -> None:
    """Redefinição da senha, reinício do MFA, suspensão e pedido de exclusão."""
    db.execute(
        update(NavegadorConfirmado)
        .where(NavegadorConfirmado.usuario_id == usuario_id, NavegadorConfirmado.encerrado_em.is_(None))
        .values(encerrado_em=agora)
    )
