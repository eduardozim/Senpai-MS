"""Compartilhamentos e revisões humanas em `/api/v1/dojos/{id}` (F06-07a, #116; decisões T1 a T3).

Todas as rotas exigem a sessão completa (com MFA) e um vínculo no dojo. O kendoca concede a leitura a um professor ou
gestor do próprio dojo; quem recebe lê sessões, análises, eventos e histórico pelas rotas de sempre, com
`kendoca_id` nas listas. Dojo de que a pessoa não participa responde 404 (`nao-encontrado`); no próprio dojo, sem o
papel ou sem o compartilhamento, 403 (`sem-permissao`).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StringConstraints

from senpai_backend.analises.servico import LIMITE_PADRAO
from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import ServicoCompartilhamentos, conferir_origem
from senpai_backend.api.erros import documentar
from senpai_backend.api.rotas.analises import Antes, Limite, erros_analises
from senpai_backend.api.rotas.dojos import Graduacao
from senpai_backend.compartilhamento.servico import Concedido, RevisaoFeita
from senpai_backend.models.dominio import REVIEW_NOTES_MAX

router = APIRouter(prefix=f"{PREFIXO}/dojos", tags=["compartilhamentos"], dependencies=[Depends(conferir_origem)])

Notas = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=REVIEW_NOTES_MAX)]
Veredito = Literal["VALIDO", "INVALIDO", "INCONCLUSIVO"]


class NovoCompartilhamento(BaseModel):
    destinatario_email: str = Field(max_length=320, description="E-mail de um professor ou gestor ativo do dojo")
    videos: bool = Field(default=False, description="Também a URL de leitura dos vídeos")


class PessoaSaida(BaseModel):
    id: uuid.UUID
    nome: str
    graduacao: Graduacao | None = Field(description="Código da graduação; nulo quando não informada")


class CompartilhamentoSaida(BaseModel):
    id: uuid.UUID
    pessoa: PessoaSaida = Field(description="O destinatário, para quem concedeu; o titular, para quem recebeu")
    videos: bool
    concedido_em: datetime
    revogado_em: datetime | None


class NovaRevisao(BaseModel):
    """`discorda` exige o `veredito` do revisor; `confirma` e `falso_positivo` não o aceitam."""

    decisao: Literal["confirma", "discorda", "falso_positivo"]
    veredito: Veredito | None = None
    notas: Notas | None = None


class RevisaoSaida(BaseModel):
    id: uuid.UUID
    evento_id: uuid.UUID
    analise_id: uuid.UUID
    avaliacao_id: uuid.UUID
    revisor_id: uuid.UUID
    revisor_nome: str
    graduacao_revisor: str | None = Field(description="Graduação de quem revisou, no momento da revisão")
    decisao: Literal["confirma", "discorda", "falso_positivo"]
    veredito: Veredito | None
    notas: str | None
    criada_em: datetime


def _compartilhamento(item: Concedido) -> CompartilhamentoSaida:
    c, p = item.compartilhamento, item.pessoa
    return CompartilhamentoSaida(
        id=c.id,
        pessoa=PessoaSaida(id=p.id, nome=p.nome, graduacao=p.graduacao),  # type: ignore[arg-type]
        videos=c.videos,
        concedido_em=c.concedido_em,
        revogado_em=c.revogado_em,
    )


def _revisao(item: RevisaoFeita) -> RevisaoSaida:
    r = item.revisao
    return RevisaoSaida(
        id=r.id,
        evento_id=item.evento_id,
        analise_id=item.analise_id,
        avaliacao_id=r.avaliacao_id,
        revisor_id=r.revisor_id,
        revisor_nome=item.revisor_nome,
        graduacao_revisor=r.graduacao_revisor,
        decisao=r.decisao,  # type: ignore[arg-type]
        veredito=r.veredito,  # type: ignore[arg-type]
        notas=r.notas,
        criada_em=r.criada_em,
    )


@router.post(
    "/{dojo_id}/compartilhamentos",
    status_code=201,
    summary="O kendoca concede a leitura das próprias análises a um professor ou gestor do dojo",
    responses=erros_analises(
        documentar(409, "compartilhamento-conflito"),
        documentar(422, "destinatario-invalido", "email-invalido", "entrada-invalida"),
    ),
)
def conceder(
    dojo_id: uuid.UUID, dados: NovoCompartilhamento, servico: ServicoCompartilhamentos
) -> CompartilhamentoSaida:
    return _compartilhamento(servico.conceder(dojo_id, dados.destinatario_email, dados.videos))


@router.get(
    "/{dojo_id}/compartilhamentos",
    summary="Os compartilhamentos que a pessoa concedeu, vigentes e revogados",
    responses=erros_analises(),
)
def concedidos(dojo_id: uuid.UUID, servico: ServicoCompartilhamentos) -> list[CompartilhamentoSaida]:
    return [_compartilhamento(item) for item in servico.concedidos(dojo_id)]


@router.get(
    "/{dojo_id}/compartilhamentos/recebidos",
    summary="Os compartilhamentos vigentes recebidos (professor e gestor)",
    responses=erros_analises(),
)
def recebidos(dojo_id: uuid.UUID, servico: ServicoCompartilhamentos) -> list[CompartilhamentoSaida]:
    return [_compartilhamento(item) for item in servico.recebidos(dojo_id)]


@router.delete(
    "/{dojo_id}/compartilhamentos/{compartilhamento_id}",
    status_code=204,
    summary="Revoga o compartilhamento sem apagá-lo (só o titular); vale na próxima requisição",
    responses=erros_analises(documentar(409, "compartilhamento-encerrado")),
)
def revogar(dojo_id: uuid.UUID, compartilhamento_id: uuid.UUID, servico: ServicoCompartilhamentos) -> None:
    servico.revogar(dojo_id, compartilhamento_id)


@router.post(
    "/{dojo_id}/eventos/{evento_id}/revisoes",
    status_code=201,
    summary="O professor com o compartilhamento revisa a avaliação do golpe; a avaliação original fica como está",
    responses=erros_analises(
        documentar(409, "evento-sem-avaliacao"),
        documentar(422, "revisao-invalida", "entrada-invalida"),
    ),
)
def revisar(
    dojo_id: uuid.UUID, evento_id: uuid.UUID, dados: NovaRevisao, servico: ServicoCompartilhamentos
) -> RevisaoSaida:
    return _revisao(servico.revisar(dojo_id, evento_id, dados.decisao, dados.veredito, dados.notas))


@router.get(
    "/{dojo_id}/eventos/{evento_id}/revisoes",
    summary="As revisões do golpe, para o titular e quem tem o compartilhamento",
    responses=erros_analises(),
)
def revisoes(dojo_id: uuid.UUID, evento_id: uuid.UUID, servico: ServicoCompartilhamentos) -> list[RevisaoSaida]:
    return [_revisao(item) for item in servico.revisoes(dojo_id, evento_id)]


@router.get(
    "/{dojo_id}/revisoes/recebidas",
    summary="As revisões dos próprios golpes, da mais nova para a mais antiga",
    responses=erros_analises(),
)
def recebidas(
    dojo_id: uuid.UUID, servico: ServicoCompartilhamentos, limite: Limite = LIMITE_PADRAO, antes: Antes = None
) -> list[RevisaoSaida]:
    return [_revisao(item) for item in servico.recebidas(dojo_id, limite, antes)]
