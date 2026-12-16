"""Limite de admissão, pool do banco e 503 `servidor-ocupado` (#131, decisões X4 e X5), sem banco."""

from __future__ import annotations

import asyncio

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.engine import make_url
from sqlalchemy.exc import TimeoutError as PoolEsgotado

from senpai_backend.api import config, erros, logs
from senpai_backend.api.admissao import Admissao, MiddlewareAdmissao, ServidorOcupado
from senpai_backend.api.app import create_app
from senpai_backend.db import POOL_TIMEOUT_S, create_db_engine

URL = "postgresql+psycopg://senpai:x@127.0.0.1:5432/senpai_db"


def test_vagas_e_espera() -> None:
    admissao = Admissao(1, espera_s=0.05)

    async def cenario() -> None:
        async with admissao.vaga():
            with pytest.raises(ServidorOcupado):
                async with admissao.vaga():
                    pass  # pragma: no cover
        async with admissao.vaga():  # liberada no fim do bloco
            pass

    asyncio.run(cenario())
    asyncio.run(cenario())  # outro laço de eventos: outro semáforo


def _app(admissao: Admissao, liberar: asyncio.Event) -> FastAPI:
    app = FastAPI()
    erros.registrar(app)

    @app.get("/api/v1/lenta")
    async def lenta() -> dict[str, bool]:
        await liberar.wait()
        return {"ok": True}

    @app.get("/api/v1/health")
    async def health() -> dict[str, bool]:
        return {"ok": True}

    @app.get("/api/v1/pool")
    async def pool() -> None:
        raise PoolEsgotado("pool esgotado")

    app.add_middleware(MiddlewareAdmissao, admissao=admissao)
    app.add_middleware(logs.MiddlewareRequisicao)
    return app


def test_middleware_espera_e_recusa() -> None:
    async def cenario() -> None:
        liberar = asyncio.Event()
        app = _app(Admissao(2, espera_s=0.1), liberar)
        transporte = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transporte, base_url="http://t") as http:
            ocupadas = [asyncio.create_task(http.get("/api/v1/lenta")) for _ in range(2)]
            await asyncio.sleep(0.02)
            recusada = await http.get("/api/v1/lenta")
            assert recusada.status_code == 503
            assert recusada.headers["Retry-After"] == "1"
            corpo = recusada.json()
            assert corpo["codigo"] == "servidor-ocupado"
            assert corpo["request_id"] == recusada.headers["X-Request-ID"]
            assert (await http.get("/api/v1/health")).status_code == 200  # fora do limite
            liberar.set()
            assert [r.status_code for r in await asyncio.gather(*ocupadas)] == [200, 200]
            assert (await http.get("/api/v1/lenta")).status_code == 200

    asyncio.run(cenario())


def test_pool_esgotado_vira_503() -> None:
    async def cenario() -> None:
        app = _app(Admissao(2), asyncio.Event())
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as http:
            r = await http.get("/api/v1/pool")
        assert r.status_code == 503
        assert r.headers["Retry-After"] == "1"
        assert r.json()["codigo"] == "servidor-ocupado"

    asyncio.run(cenario())


def test_variavel_de_conexoes() -> None:
    assert config.carregar({}).conexoes_db == config.CONEXOES_PADRAO == 20
    assert config.carregar({config.CONEXOES_ENV: " 5 "}).conexoes_db == 5
    for invalido in ("1", "81", "dez", "-3", "2.5"):
        with pytest.raises(ValueError, match=config.CONEXOES_ENV):
            config.carregar({config.CONEXOES_ENV: invalido})


def test_pool_da_api() -> None:
    engine = create_db_engine(make_url(URL), conexoes=7)
    assert (engine.pool.size(), engine.pool.timeout()) == (7, POOL_TIMEOUT_S)  # type: ignore[attr-defined]
    assert engine.pool._max_overflow == 0  # type: ignore[attr-defined]
    padrao = create_db_engine(make_url(URL))
    assert padrao.pool.size() == 5  # type: ignore[attr-defined]
    app = create_app(config.Configuracao(database_url=make_url(URL), conexoes_db=3))
    assert app.state.engine.pool.size() == 3
    assert app.state.admissao.vagas == 3
