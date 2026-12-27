"""Log de requisições e cabeçalhos comuns (F06-02, #106).

Uma linha JSON por requisição no logger `senpai.api`: `request_id`, método, modelo da rota (como
`/api/v1/health`, nunca o caminho bruto), status, duração e, se houve exceção, só o tipo dela.
Nunca registra query string, cabeçalhos, cookies, corpo nem a mensagem da exceção.

O middleware também:
- gera o ID da requisição e o devolve em `X-Request-ID`;
- põe `X-Content-Type-Options: nosniff` e `Cache-Control: no-store` em toda resposta (desde a F06-03, as de
  identidade levam segredos);
- transforma uma exceção não tratada no problema genérico `erro-interno` (500).

O log de acesso do uvicorn repete o caminho com a query string; por isso a imagem o desliga (`--no-access-log`). Essa
opção não alcança os WebSockets: o uvicorn escreve o IP e o caminho inteiro de cada um no log geral dele. Aqui essas
linhas são descartadas, e entra uma própria, só com o modelo da rota e o resultado (#266).
"""

from __future__ import annotations

import json
import logging
import sys
import time
import uuid

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from senpai_backend.api import erros

LOGGER = "senpai.api"
logger = logging.getLogger(LOGGER)


class _SaidaPadrao(logging.Handler):
    """Escreve no `sys.stdout` do momento, uma linha por registro."""

    def emit(self, record: logging.LogRecord) -> None:
        sys.stdout.write(self.format(record) + "\n")
        sys.stdout.flush()


class _SemWebSocketDoUvicorn(logging.Filter):
    """Descarta as linhas `IP - "WebSocket /caminho?query" ...` do uvicorn."""

    def filter(self, record: logging.LogRecord) -> bool:
        return '"WebSocket ' not in str(record.msg)


def configurar() -> None:
    """Liga a saída do logger `senpai.api` no stdout e filtra o do uvicorn. Pode ser chamada mais de uma vez."""
    uvicorn = logging.getLogger("uvicorn.error")
    if not any(isinstance(f, _SemWebSocketDoUvicorn) for f in uvicorn.filters):
        uvicorn.addFilter(_SemWebSocketDoUvicorn())
    if not any(isinstance(h, _SaidaPadrao) for h in logger.handlers):
        logger.addHandler(_SaidaPadrao())
    logger.setLevel(logging.INFO)
    logger.propagate = False


def _registrar(campos: dict[str, object]) -> None:
    logger.info(json.dumps(campos, ensure_ascii=False))


def evento(nome: str, **campos: object) -> None:
    """Uma linha de um evento fora das requisições (como a limpeza do gateway), só com códigos e IDs."""
    _registrar({"evento": nome, **campos})


class MiddlewareRequisicao:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "websocket":
            await self._websocket(scope, receive, send)
            return
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        inicio = time.perf_counter()
        status = 500
        iniciada = False
        tipo_erro: str | None = None

        async def enviar(message: Message) -> None:
            nonlocal status, iniciada
            if message["type"] == "http.response.start":
                iniciada = True
                status = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
                headers["X-Content-Type-Options"] = "nosniff"
                headers["Cache-Control"] = "no-store"
            await send(message)

        try:
            await self.app(scope, receive, enviar)
        except Exception as exc:
            tipo_erro = type(exc).__name__
            if iniciada:
                # A resposta já começou: não há como trocá-la por um problema.
                status = 500
                raise
            await erros.resposta(500, "erro-interno", request_id)(scope, receive, enviar)
        finally:
            rota = getattr(scope.get("route"), "path", None)
            campos: dict[str, object] = {
                "evento": "requisicao",
                "request_id": request_id,
                "metodo": scope["method"],
                "rota": rota,
                "status": status,
                "duracao_ms": round((time.perf_counter() - inicio) * 1000, 1),
            }
            if tipo_erro is not None:
                campos["erro"] = tipo_erro
            _registrar(campos)

    async def _websocket(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Uma linha por WebSocket, no aceite ou na recusa: sem o IP, o caminho bruto ou a query string."""
        decidido = False

        async def enviar(message: Message) -> None:
            nonlocal decidido
            if not decidido and message["type"] in ("websocket.accept", "websocket.close"):
                decidido = True
                aceito = message["type"] == "websocket.accept"
                campos: dict[str, object] = {
                    "evento": "websocket",
                    "rota": getattr(scope.get("route"), "path", None),
                    "resultado": "aceito" if aceito else "recusado",
                }
                if not aceito:
                    campos["codigo"] = message.get("code")
                _registrar(campos)
            await send(message)

        await self.app(scope, receive, enviar)
