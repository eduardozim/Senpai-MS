"""Aplicação FastAPI do SenpAI (F06-02, #106).

Subir localmente: `uvicorn senpai_backend.api.app:create_app --factory --no-access-log` (docs/SETUP.md).

- **Prefixo:** todas as rotas, a documentação (`/api/v1/docs`) e o contrato (`/api/v1/openapi.json`) ficam em
  `/api/v1` (decisão N6).
- **Contrato:** `apps/backend/openapi.json`, gerado por `python -m senpai_backend openapi`; um teste falha se ele
  divergir do código.
- **Telemetria:** a do FastAPI (OpenTelemetry) fica desligada. Ela registraria mensagens de exceção e stack
  traces, que podem conter dados.
- **Banco:** o engine é criado sem conectar e descartado no fim do processo.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import version
from typing import Any

from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi
from fastapi.telemetry import TelemetryConfig
from pydantic.json_schema import models_json_schema

from senpai_backend.api import erros, logs
from senpai_backend.api.config import PREFIXO, Configuracao, carregar
from senpai_backend.api.rotas import sistema
from senpai_backend.db import create_db_engine

TITULO = "SenpAI API"
DESCRICAO = "API do SenpAI. Erros no formato RFC 9457 (`application/problem+json`), com `codigo` estável."
TELEMETRIA_DESLIGADA: TelemetryConfig = {
    "tracing": False,
    "metrics": False,
    "logs": False,
    "operation_spans": False,
    "auto_configure": False,
}


def revisoes_esperadas() -> set[str]:
    """As revisões mais novas (heads) das migrações empacotadas com o backend."""
    config = Config()
    config.set_main_option("script_location", "senpai_backend:migrations")
    return set(ScriptDirectory.from_config(config).get_heads())


@asynccontextmanager
async def _ciclo(app: FastAPI) -> AsyncIterator[None]:
    try:
        yield
    finally:
        if app.state.engine is not None:
            app.state.engine.dispose()


def _openapi(app: FastAPI) -> dict[str, Any]:
    if app.openapi_schema is None:
        esquema = get_openapi(
            title=app.title,
            version=app.version,
            openapi_version=app.openapi_version,
            description=app.description,
            routes=app.routes,
        )
        _, definicoes = models_json_schema(
            [(erros.Problema, "serialization")], ref_template="#/components/schemas/{model}"
        )
        esquema.setdefault("components", {}).setdefault("schemas", {}).update(definicoes["$defs"])
        app.openapi_schema = esquema
    return app.openapi_schema


def create_app(config: Configuracao | None = None) -> FastAPI:
    """Cria a aplicação. Sem `config`, lê as variáveis de ambiente."""
    config = carregar() if config is None else config
    logs.configurar()
    app = FastAPI(
        title=TITULO,
        version=version("senpai-backend"),
        description=DESCRICAO,
        docs_url=f"{PREFIXO}/docs",
        redoc_url=None,
        swagger_ui_oauth2_redirect_url=None,
        openapi_url=f"{PREFIXO}/openapi.json",
        lifespan=_ciclo,
        telemetry=TELEMETRIA_DESLIGADA,
    )
    app.state.engine = None if config.database_url is None else create_db_engine(config.database_url)
    app.state.revisoes = revisoes_esperadas()
    erros.registrar(app)
    app.add_middleware(logs.MiddlewareRequisicao)
    app.include_router(sistema.router)
    app.openapi = lambda: _openapi(app)  # type: ignore[method-assign]
    return app
