"""Dependências das rotas: banco, identidade, sessão do cookie e conferência de origem (F06-03, #108).

- **Banco:** uma sessão (`Session`) por requisição, com commit no fim; a identidade e os dojos dividem a mesma.
- **RLS** (F06-04, #110; Q3): depois da autenticação, o usuário entra no contexto da transação; o dojo, só quando
  o serviço de dojos confere o acesso.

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
from senpai_backend.dojos import contexto
from senpai_backend.dojos.servico import Dojos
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


def sessao_db(request: Request) -> Iterator[Session]:
    """Uma transação por requisição: commit no fim; rollback se a rota levantar erro."""
    fabrica = request.app.state.sessoes
    if fabrica is None:
        raise ProblemaHTTP(503, "banco-nao-configurado")
    with fabrica() as db:
        yield db
        db.commit()


SessaoDb = Annotated[Session, Depends(sessao_db)]


def servico(request: Request, db: SessaoDb) -> Identidade:
    config = request.app.state.config.identidade
    if config is None:
        raise ProblemaHTTP(503, "identidade-nao-configurada")
    return Identidade(db, config, request.app.state.email, request.app.state.relogio)


Servico = Annotated[Identidade, Depends(servico)]


def ip(request: Request) -> str:
    """O IP só serve aos limites de tentativas, e entra no banco como HMAC (P4)."""
    return request.client.host if request.client is not None else "desconhecido"


def autenticado(request: Request, identidade: Servico, db: SessaoDb) -> Autenticacao:
    auth = identidade.autenticar(request.cookies.get(COOKIE))
    contexto.declarar_usuario(db, auth.usuario.id)
    return auth


def pre_sessao(request: Request, identidade: Servico) -> Autenticacao:
    return identidade.autenticar(request.cookies.get(COOKIE), ("pendente_mfa",))


def qualquer_sessao(request: Request, identidade: Servico) -> Autenticacao:
    return identidade.autenticar(request.cookies.get(COOKIE), ("ativa", "pendente_mfa"))


Autenticado = Annotated[Autenticacao, Depends(autenticado)]
PreSessao = Annotated[Autenticacao, Depends(pre_sessao)]
QualquerSessao = Annotated[Autenticacao, Depends(qualquer_sessao)]


def dojos(request: Request, auth: Autenticado, db: SessaoDb) -> Dojos:
    config = request.app.state.config.identidade
    assert config is not None  # `autenticado` já exigiu a identidade
    return Dojos(db, auth, request.app.state.email, config.app_url, request.app.state.relogio)


ServicoDojos = Annotated[Dojos, Depends(dojos)]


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
