"""Rotas de sistema: `/health` e `/ready`, sem autenticação e sem dados (decisão O2; F06-02, #106).

- `/health`: o processo está de pé. Não toca no banco.
- `/ready`: o banco responde e está na revisão mais nova do Alembic. Senão, 503 com `banco-nao-configurado`,
  `banco-indisponivel` ou `esquema-desatualizado`.
"""

from __future__ import annotations

from typing import Literal

from alembic.runtime.migration import MigrationContext
from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from senpai_backend.api.config import PREFIXO
from senpai_backend.api.erros import ProblemaHTTP, documentar

# O prefixo fica no roteador, e não no include_router, para que a rota guarde o caminho completo, usado no log.
router = APIRouter(prefix=PREFIXO, tags=["sistema"])


class Saude(BaseModel):
    status: Literal["ok"]


class Prontidao(BaseModel):
    status: Literal["pronto"]


@router.get("/health", summary="O processo da API está de pé")
def health() -> Saude:
    return Saude(status="ok")


@router.get(
    "/ready",
    summary="O banco responde e o esquema está na revisão esperada",
    responses=documentar(503, "banco-nao-configurado", "banco-indisponivel", "esquema-desatualizado"),
)
def ready(request: Request) -> Prontidao:
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise ProblemaHTTP(503, "banco-nao-configurado")
    try:
        with engine.connect() as conn:
            atuais = set(MigrationContext.configure(conn).get_current_heads())
    except SQLAlchemyError:
        raise ProblemaHTTP(503, "banco-indisponivel") from None
    if atuais != request.app.state.revisoes:
        raise ProblemaHTTP(503, "esquema-desatualizado")
    return Prontidao(status="pronto")
