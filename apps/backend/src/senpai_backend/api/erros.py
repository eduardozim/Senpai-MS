"""Erros da API no formato RFC 9457, `application/problem+json` (decisão N6; F06-02, #106).

- **Código estável:** cada problema tem um `codigo`, que o cliente usa no lugar do texto; o `type` é `urn:senpai:erro:`
  seguido dele.
- **Sem valores enviados:** os erros de validação dizem só o local e o tipo, nunca o valor nem a mensagem do Pydantic.
- **500 genérico:** a resposta não descreve a falha; o log guarda só o tipo da exceção (`logs.py`).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

MEDIA_TYPE = "application/problem+json"

TITULOS: dict[str, str] = {
    "nao-encontrado": "Recurso não encontrado",
    "metodo-nao-permitido": "Método não permitido",
    "entrada-invalida": "Entrada inválida",
    "erro-interno": "Erro interno",
    "banco-nao-configurado": "Banco de dados não configurado",
    "banco-indisponivel": "Banco de dados indisponível",
    "esquema-desatualizado": "Esquema do banco fora da revisão esperada",
    "erro-http": "Erro na requisição",
}

_POR_STATUS = {404: "nao-encontrado", 405: "metodo-nao-permitido"}


class ErroCampo(BaseModel):
    local: list[str]
    tipo: str


class Problema(BaseModel):
    """Corpo de erro (RFC 9457) com as extensões `codigo`, `request_id` e `erros`."""

    type: str
    title: str
    status: int
    codigo: str
    detail: str | None = None
    request_id: str | None = None
    erros: list[ErroCampo] | None = None


class ProblemaHTTP(Exception):
    """Erro de uma rota que vira um problema com `codigo` conhecido."""

    def __init__(self, status: int, codigo: str) -> None:
        super().__init__(codigo)
        self.status = status
        self.codigo = codigo


def resposta(
    status: int,
    codigo: str,
    request_id: str | None,
    *,
    erros: list[ErroCampo] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    corpo = Problema(
        type=f"urn:senpai:erro:{codigo}",
        title=TITULOS[codigo],
        status=status,
        codigo=codigo,
        request_id=request_id,
        erros=erros,
    )
    return JSONResponse(corpo.model_dump(exclude_none=True), status_code=status, headers=headers, media_type=MEDIA_TYPE)


def documentar(status: int, *codigos: str) -> dict[int | str, dict[str, Any]]:
    """Resposta de erro para o OpenAPI de uma rota, com o corpo `Problema` e os códigos possíveis."""
    descricao = "; ".join(f"{TITULOS[codigo]} (`{codigo}`)" for codigo in codigos)
    esquema = {"$ref": "#/components/schemas/Problema"}
    return {status: {"description": descricao, "content": {MEDIA_TYPE: {"schema": esquema}}}}


def _request_id(request: Request) -> str | None:
    valor = getattr(request.state, "request_id", None)
    return valor if isinstance(valor, str) else None


async def _problema(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ProblemaHTTP)
    return resposta(exc.status, exc.codigo, _request_id(request))


async def _http(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    codigo = _POR_STATUS.get(exc.status_code, "erro-http")
    return resposta(exc.status_code, codigo, _request_id(request), headers=exc.headers)


async def _validacao(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    erros = [ErroCampo(local=[str(parte) for parte in e["loc"]], tipo=str(e["type"])) for e in exc.errors()]
    return resposta(422, "entrada-invalida", _request_id(request), erros=erros)


def registrar(app: FastAPI) -> None:
    """Instala os tratadores de erro e o esquema `Problema` no OpenAPI."""
    app.add_exception_handler(ProblemaHTTP, _problema)
    app.add_exception_handler(StarletteHTTPException, _http)
    app.add_exception_handler(RequestValidationError, _validacao)
