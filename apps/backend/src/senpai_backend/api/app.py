"""Aplicação FastAPI do SenpAI (F06-02, #106).

Subir localmente: `uvicorn senpai_backend.api.app:create_app --factory --no-access-log` (docs/SETUP.md).

- **Prefixo:** todas as rotas, a documentação (`/api/v1/docs`) e o contrato (`/api/v1/openapi.json`) ficam em
  `/api/v1` (decisão N6).
- **Contrato:** `apps/backend/openapi.json`, gerado por `python -m senpai_backend openapi`; um teste falha se ele
  divergir do código.
- **Telemetria:** a do FastAPI (OpenTelemetry) fica desligada. Ela registraria mensagens de exceção e stack
  traces, que podem conter dados.
- **Banco:** o engine é criado sem conectar e descartado no fim do processo.
- **Identidade** (F06-03, #108): rotas `/api/v1/auth` e `/api/v1/me`; o e-mail local é criado aqui, se configurado.
- **Dojos** (F06-04, #110): rotas `/api/v1/dojos` e `/api/v1/convites`. As sessões do banco declaram o contexto do
  RLS em cada transação (`senpai_backend.dojos.contexto`).
- **Vídeos e keypoints** (F06-05, #112): rotas `/api/v1/dojos/{id}/sessoes`, `/api/v1/dojos/{id}/videos` e
  `/api/v1/objetos`. O armazenamento local só liga com a pasta dos objetos e a chave da identidade.
- **Análises** (F06-06, #114): rotas `/api/v1/dojos/{id}/sessoes` (listagem), `.../analises`, `.../tarefas` e
  `.../historico`, e o WebSocket `/api/v1/ws`. A análise roda no trabalhador (`python -m senpai_backend
  trabalhador`), não na API.
- **Privacidade** (F06-07c1, #118): rotas `/api/v1/termos`, `/api/v1/dojos/{id}/consentimentos` e
  `/api/v1/responsaveis`.
- **Concorrência** (#131): no máximo `SENPAI_API_CONEXOES_DB` requisições usam o banco ao mesmo tempo, e o pool tem
  esse tamanho (`senpai_backend.api.admissao`). Acima disso, a requisição espera; depois de 10 s, 503
  `servidor-ocupado`.
- **Gateway RTSP** (F08-08b, #233; ADR 0016): com `SENPAI_GATEWAY_*`, as rotas `.../fonte-rtsp` falam com a API de
  controle do MediaMTX, o gancho `/api/v1/interno/gateway/autorizar` (fora do OpenAPI) responde a ele, e uma tarefa
  apaga os caminhos vencidos na partida e a cada 60 s (B8).
- **Celular na conta** (F08-08f, #256): rotas `/api/v1/me/cameras`, com os anúncios do app só na memória deste
  processo (`senpai_backend.midia.cameras`).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from importlib.metadata import version
from typing import Any

import anyio.to_thread
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi
from fastapi.telemetry import TelemetryConfig
from pydantic.json_schema import models_json_schema
from sqlalchemy.orm import Session, sessionmaker

from senpai_backend.api import erros, logs
from senpai_backend.api.admissao import Admissao, MiddlewareAdmissao
from senpai_backend.api.config import PREFIXO, Configuracao, carregar
from senpai_backend.api.rotas import (
    admin,
    analises,
    auth,
    busca,
    cameras,
    celulares,
    compartilhamentos,
    conta,
    convites,
    curadoria,
    dojos,
    ensino,
    laboratorio,
    lutadores,
    objetos,
    perfil,
    preparacao,
    preparacao_ia,
    privacidade,
    sessoes,
    sistema,
    transmissoes,
    videos,
    ws,
)
from senpai_backend.api.rotas import gateway as rota_gateway
from senpai_backend.armazenamento.local import ArmazenamentoLocal
from senpai_backend.armazenamento.urls import Urls
from senpai_backend.db import create_db_engine
from senpai_backend.dojos import contexto
from senpai_backend.identidade.email import EmailEmPasta
from senpai_backend.midia import gateway
from senpai_backend.midia.cameras import Cameras

TITULO = "SenpAI API"
DESCRICAO = (
    "API do SenpAI. Erros no formato RFC 9457 (`application/problem+json`), com `codigo` estável. "
    "Com o servidor ocupado, qualquer rota pode responder 503 `servidor-ocupado`, com `Retry-After`."
)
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


INTERVALO_LIMPEZA_S = 60.0


async def _limpar_gateway(app: FastAPI) -> None:
    """Apaga os caminhos vencidos do gateway (B8): na partida e a cada `gateway_intervalo` segundos."""
    while True:
        try:
            await anyio.to_thread.run_sync(gateway.limpar, app.state.gateway, app.state.relogio())
        except gateway.GatewayIndisponivel:
            logs.evento("gateway-indisponivel", acao="limpar")
        await asyncio.sleep(app.state.gateway_intervalo)


@asynccontextmanager
async def _ciclo(app: FastAPI) -> AsyncIterator[None]:
    limpeza = None if app.state.gateway is None else asyncio.create_task(_limpar_gateway(app))
    try:
        yield
    finally:
        if limpeza is not None:
            limpeza.cancel()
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


def _agora() -> datetime:
    return datetime.now(UTC)


def create_app(config: Configuracao | None = None, relogio: Callable[[], datetime] | None = None) -> FastAPI:
    """Cria a aplicação. Sem `config`, lê as variáveis de ambiente. `relogio` só muda nos testes."""
    config = carregar() if config is None else config
    logs.configurar()
    app = FastAPI(
        title=TITULO,
        version=version("senpai-backend"),
        description=DESCRICAO,
        docs_url=f"{PREFIXO}/docs" if config.docs else None,
        redoc_url=None,
        swagger_ui_oauth2_redirect_url=None,
        openapi_url=f"{PREFIXO}/openapi.json",
        lifespan=_ciclo,
        telemetry=TELEMETRIA_DESLIGADA,
    )
    app.state.engine = None
    if config.database_url is not None:
        app.state.engine = create_db_engine(config.database_url, conexoes=config.conexoes_db)
    app.state.admissao = Admissao(config.conexoes_db)
    app.state.sessoes = None
    if app.state.engine is not None:
        app.state.sessoes = sessionmaker(app.state.engine, class_=Session)
        contexto.instalar(app.state.sessoes)
    app.state.revisoes = revisoes_esperadas()
    app.state.config = config
    app.state.relogio = _agora if relogio is None else relogio
    app.state.email = None if config.identidade is None else EmailEmPasta(config.identidade.email_dir)
    app.state.urls = None if config.identidade is None else Urls(config.identidade.chaves)
    app.state.armazenamento = None
    app.state.ws_intervalo = ws.INTERVALO
    app.state.ws_inatividade = transmissoes.INATIVIDADE
    if config.identidade is not None and config.midia is not None:
        app.state.armazenamento = ArmazenamentoLocal(config.midia.objetos_dir, config.identidade.chaves)
    app.state.gateway = None if config.gateway is None else gateway.Gateway(config.gateway)
    app.state.gateway_intervalo = INTERVALO_LIMPEZA_S
    app.state.cameras = Cameras()
    erros.registrar(app)
    # A admissão fica por dentro do log, para que o 503 saia no log com o ID da requisição.
    app.add_middleware(MiddlewareAdmissao, admissao=app.state.admissao)
    app.add_middleware(logs.MiddlewareRequisicao)
    app.include_router(sistema.router)
    app.include_router(auth.router)
    app.include_router(perfil.router)
    app.include_router(dojos.router)
    app.include_router(convites.router)
    app.include_router(sessoes.router)
    app.include_router(videos.router)
    app.include_router(objetos.router)
    app.include_router(analises.router)
    app.include_router(compartilhamentos.router)
    app.include_router(ensino.router)
    app.include_router(privacidade.router)
    app.include_router(conta.router)
    app.include_router(preparacao.router)
    app.include_router(preparacao_ia.router)
    app.include_router(admin.router)
    app.include_router(laboratorio.router)
    app.include_router(lutadores.router)
    app.include_router(curadoria.router)
    app.include_router(busca.admin)
    app.include_router(busca.coletor)
    app.include_router(ws.router)
    app.include_router(cameras.router)
    app.include_router(celulares.router)
    app.include_router(transmissoes.router)
    app.include_router(transmissoes.ws_router)
    app.include_router(rota_gateway.router)
    app.openapi = lambda: _openapi(app)  # type: ignore[method-assign]
    return app
