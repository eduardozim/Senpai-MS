"""Perfil da própria conta: `GET /api/v1/me` e `PATCH /api/v1/me` (F06-03, #108).

Só o nome muda aqui. Trocar o e-mail fica para uma etapa própria. Desde a #173 (ADR 0014), a graduação é atribuída
pelo gestor do dojo ou pelo administrador: o perfil só a mostra, e `PATCH /me` recusa o campo com 422.
Desde a F06-04 (#110), o perfil mostra também os vínculos ativos e se a conta administra a plataforma.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import Autenticado, Servico, ServicoDojos, conferir_origem
from senpai_backend.api.erros import documentar
from senpai_backend.api.rotas.dojos import Graduacao, VinculoSaida, meu_vinculo_saida
from senpai_backend.dojos.servico import Dojos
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
    graduacao: Graduacao | None = Field(description="Código da graduação; nulo quando não informada")
    data_nascimento: date
    mfa_ativo: bool
    criado_em: datetime
    administrador: bool
    vinculos: list[VinculoSaida]


class AlteracaoPerfil(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)] | None = None


def _perfil(auth: Autenticacao, identidade: Identidade, dojos: Dojos) -> Perfil:
    u = auth.usuario
    return Perfil(
        id=u.id,
        email=u.email,
        nome=u.nome,
        graduacao=u.graduacao,  # type: ignore[arg-type]
        data_nascimento=u.data_nascimento,
        mfa_ativo=identidade.mfa_ativo(u),
        criado_em=u.criado_em,
        administrador=dojos.administrador,
        vinculos=[meu_vinculo_saida(v) for v in dojos.meus_vinculos()],
    )


@router.get("/me", summary="Perfil da conta autenticada", responses=_RESPOSTAS)
def ver(auth: Autenticado, identidade: Servico, dojos: ServicoDojos) -> Perfil:
    return _perfil(auth, identidade, dojos)


@router.patch(
    "/me",
    summary="Altera o nome; a graduação não muda aqui (422)",
    responses={**_RESPOSTAS, **documentar(422, "entrada-invalida")},
)
def alterar(dados: AlteracaoPerfil, auth: Autenticado, identidade: Servico, dojos: ServicoDojos) -> Perfil:
    campos: dict[str, str | None] = {nome: getattr(dados, nome) for nome in dados.model_fields_set}
    identidade.alterar_perfil(auth, campos)
    return _perfil(auth, identidade, dojos)
