"""Perfil da própria conta: `GET /api/v1/me` e `PATCH /api/v1/me` (F06-03, #108).

Só nome e graduação mudam aqui. Trocar o e-mail fica para uma etapa própria.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StringConstraints

from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import Autenticado, Servico, conferir_origem
from senpai_backend.api.erros import documentar
from senpai_backend.identidade.servico import Autenticacao, Identidade

router = APIRouter(prefix=PREFIXO, tags=["perfil"], dependencies=[Depends(conferir_origem)])

_RESPOSTAS = {
    **documentar(401, "nao-autenticado", "sessao-expirada"),
    **documentar(403, "conta-suspensa", "origem-recusada"),
    **documentar(503, "identidade-nao-configurada", "banco-nao-configurado"),
}


class Perfil(BaseModel):
    id: uuid.UUID
    email: str
    nome: str
    graduacao: str | None
    data_nascimento: date
    mfa_ativo: bool
    criado_em: datetime


class AlteracaoPerfil(BaseModel):
    nome: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)] | None = None
    graduacao: str | None = Field(default=None, max_length=40)


def _perfil(auth: Autenticacao, identidade: Identidade) -> Perfil:
    u = auth.usuario
    return Perfil(
        id=u.id,
        email=u.email,
        nome=u.nome,
        graduacao=u.graduacao,
        data_nascimento=u.data_nascimento,
        mfa_ativo=identidade.mfa_ativo(u),
        criado_em=u.criado_em,
    )


@router.get("/me", summary="Perfil da conta autenticada", responses=_RESPOSTAS)
def ver(auth: Autenticado, identidade: Servico) -> Perfil:
    return _perfil(auth, identidade)


@router.patch(
    "/me",
    summary="Altera nome e graduação; graduação nula apaga",
    responses={**_RESPOSTAS, **documentar(422, "entrada-invalida")},
)
def alterar(dados: AlteracaoPerfil, auth: Autenticado, identidade: Servico) -> Perfil:
    campos: dict[str, str | None] = {nome: getattr(dados, nome) for nome in dados.model_fields_set}
    identidade.alterar_perfil(auth, campos)
    return _perfil(auth, identidade)
