"""Rotas de sistema: `/health` e `/ready`, sem autenticação e sem dados (decisão O2; F06-02, #106).

- `/health`: o processo está de pé. Não toca no banco.
- `/ready`: o banco responde e está na revisão mais nova do Alembic. Senão, 503 com `banco-nao-configurado`,
  `banco-indisponivel` ou `esquema-desatualizado`.
- **Usuário do banco** (F06-04, #110; Q2): o `/ready` responde 503 `banco-usuario-dono` se a API estiver
  conectada como superusuário, com `BYPASSRLS` ou como dona das tabelas do `app`: o RLS não valeria.
- **Armazenamento** (F06-05, #112): se configurado, a pasta dos objetos precisa aceitar gravação; senão, 503
  `armazenamento-indisponivel`. Sem a configuração, o `/ready` não a confere (as rotas de vídeo respondem 503).
"""

from __future__ import annotations

from typing import Literal

from alembic.runtime.migration import MigrationContext
from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from senpai_backend.api.config import PREFIXO
from senpai_backend.api.erros import ProblemaHTTP, documentar

# O prefixo fica no roteador, e não no include_router, para que a rota guarde o caminho completo, usado no log.
router = APIRouter(prefix=PREFIXO, tags=["sistema"])

_DONO = text(
    "SELECT r.rolsuper OR r.rolbypassrls OR EXISTS ("
    "SELECT 1 FROM pg_catalog.pg_tables WHERE schemaname = 'app' AND tableowner = current_user) "
    "FROM pg_catalog.pg_roles AS r WHERE r.rolname = current_user"
)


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
    responses=documentar(
        503,
        "banco-nao-configurado",
        "banco-indisponivel",
        "esquema-desatualizado",
        "banco-usuario-dono",
        "armazenamento-indisponivel",
    ),
)
def ready(request: Request) -> Prontidao:
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise ProblemaHTTP(503, "banco-nao-configurado")
    try:
        with engine.connect() as conn:
            dono = bool(conn.execute(_DONO).scalar_one())
            atuais = set(MigrationContext.configure(conn).get_current_heads())
    except SQLAlchemyError:
        raise ProblemaHTTP(503, "banco-indisponivel") from None
    if dono:
        raise ProblemaHTTP(503, "banco-usuario-dono")
    if atuais != request.app.state.revisoes:
        raise ProblemaHTTP(503, "esquema-desatualizado")
    if request.app.state.armazenamento is not None:
        try:
            request.app.state.armazenamento.conferir()
        except OSError:
            raise ProblemaHTTP(503, "armazenamento-indisponivel") from None
    return Prontidao(status="pronto")
