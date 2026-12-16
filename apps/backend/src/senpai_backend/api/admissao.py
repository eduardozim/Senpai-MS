"""Limite de admissão da API (#131, decisão X4).

As rotas e as dependências síncronas rodam no threadpool do Starlette (40 threads), uma etapa de cada vez, e a
sessão do banco fica com a conexão entre as etapas. Se mais requisições pedirem conexão do que o pool tem, as que
esperam a conexão ocupam as threads, e as que já têm conexão ficam sem thread para terminar: a API para até o pool
desistir (achado C1 da F06-08c).

Por isso, no máximo `vagas` requisições usam o banco ao mesmo tempo, com `vagas` igual ao tamanho do pool. A espera
pela vaga é assíncrona e não ocupa thread. Depois de `espera_s`, a requisição recebe 503 `servidor-ocupado`, com
`Retry-After`. O `/health` não usa o banco e fica de fora; as consultas do WebSocket usam `vaga()` direto.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from starlette.types import ASGIApp, Receive, Scope, Send

from senpai_backend.api import erros
from senpai_backend.api.config import PREFIXO

ESPERA_S = 10.0
RETRY_AFTER_S = 1
LIVRES = frozenset({f"{PREFIXO}/health"})


class ServidorOcupado(Exception):
    """Nenhuma vaga abriu dentro do tempo de espera."""


class Admissao:
    def __init__(self, vagas: int, espera_s: float = ESPERA_S) -> None:
        self.vagas = vagas
        self.espera_s = espera_s
        self._laco: asyncio.AbstractEventLoop | None = None
        self._semaforo: asyncio.Semaphore | None = None

    def _atual(self) -> asyncio.Semaphore:
        # Um semáforo por laço de eventos: o uvicorn tem um só; os testes abrem um por cliente.
        laco = asyncio.get_running_loop()
        if self._semaforo is None or self._laco is not laco:
            self._laco = laco
            self._semaforo = asyncio.Semaphore(self.vagas)
        return self._semaforo

    async def entrar(self) -> asyncio.Semaphore:
        """Espera uma vaga e devolve o semáforo, para `release()` no fim."""
        semaforo = self._atual()
        try:
            await asyncio.wait_for(semaforo.acquire(), self.espera_s)
        except TimeoutError:
            raise ServidorOcupado from None
        return semaforo

    @asynccontextmanager
    async def vaga(self) -> AsyncIterator[None]:
        semaforo = await self.entrar()
        try:
            yield
        finally:
            semaforo.release()


class MiddlewareAdmissao:
    def __init__(self, app: ASGIApp, admissao: Admissao) -> None:
        self.app = app
        self.admissao = admissao

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in LIVRES:
            await self.app(scope, receive, send)
            return
        try:
            semaforo = await self.admissao.entrar()
        except ServidorOcupado:
            request_id = scope.get("state", {}).get("request_id")
            resposta = erros.resposta(503, "servidor-ocupado", request_id, headers={"Retry-After": str(RETRY_AFTER_S)})
            await resposta(scope, receive, send)
            return
        try:
            await self.app(scope, receive, send)
        finally:
            semaforo.release()
