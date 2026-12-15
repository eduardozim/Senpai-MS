"""Dependências das rotas: banco, identidade, sessão do cookie e conferência de origem (F06-03, #108).

- **Cookie** (decisão P3): `senpai_sessao`, HttpOnly, Secure, SameSite=Strict e `Path=/api`. Só leva o token;
  o banco guarda o SHA-256 dele.
- **Origem** (decisão P5): métodos que alteram estado recusam um `Origin` fora de `SENPAI_API_ORIGENS`. Com o
  cookie de sessão, o `Origin` passa a ser obrigatório; sem cookie (cadastro e login por outro cliente), só se
  confere quando vem.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from typing import Annotated

from fastapi import Depends, Request, Response
from sqlalchemy.orm import Session

from senpai_backend.api.erros import ProblemaHTTP
from senpai_backend.identidade.servico import Autenticacao, Identidade, SessaoEmitida

COOKIE = "senpai_sessao"
_METODOS_SEGUROS = frozenset({"GET", "HEAD", "OPTIONS"})


def conferir_origem(request: Request) -> None:
    if request.method in _METODOS_SEGUROS:
        return
    origem = request.headers.get("origin")
    if origem is None and COOKIE not in request.cookies:
        return
    if origem is None or origem.rstrip("/") not in request.app.state.config.origens:
        raise ProblemaHTTP(403, "origem-recusada")


def servico(request: Request) -> Iterator[Identidade]:
    """Uma transação por requisição: commit no fim; rollback se a rota levantar erro."""
    engine = request.app.state.engine
    if engine is None:
        raise ProblemaHTTP(503, "banco-nao-configurado")
    config = request.app.state.config.identidade
    if config is None:
        raise ProblemaHTTP(503, "identidade-nao-configurada")
    with Session(engine) as db:
        yield Identidade(db, config, request.app.state.email, request.app.state.relogio)
        db.commit()


Servico = Annotated[Identidade, Depends(servico)]


def ip(request: Request) -> str:
    """O IP só serve aos limites de tentativas, e entra no banco como HMAC (P4)."""
    return request.client.host if request.client is not None else "desconhecido"


def autenticado(request: Request, identidade: Servico) -> Autenticacao:
    return identidade.autenticar(request.cookies.get(COOKIE))


def pre_sessao(request: Request, identidade: Servico) -> Autenticacao:
    return identidade.autenticar(request.cookies.get(COOKIE), ("pendente_mfa",))


def qualquer_sessao(request: Request, identidade: Servico) -> Autenticacao:
    return identidade.autenticar(request.cookies.get(COOKIE), ("ativa", "pendente_mfa"))


Autenticado = Annotated[Autenticacao, Depends(autenticado)]
PreSessao = Annotated[Autenticacao, Depends(pre_sessao)]
QualquerSessao = Annotated[Autenticacao, Depends(qualquer_sessao)]


def gravar_cookie(response: Response, sessao: SessaoEmitida, agora: datetime) -> None:
    response.set_cookie(
        COOKIE,
        sessao.token,
        max_age=max(int((sessao.expira_em - agora).total_seconds()), 1),
        path="/api",
        secure=True,
        httponly=True,
        samesite="strict",
    )


def apagar_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE, path="/api", secure=True, httponly=True, samesite="strict")
