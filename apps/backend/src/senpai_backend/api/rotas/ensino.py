"""Atividades, metas e pareceres em `/api/v1/dojos/{id}` (F06-07b, #117; decisão T5).

Todas as rotas exigem a sessão completa (com MFA) e um vínculo no dojo. Atividades: professor e gestor criam, todo
membro vê. Metas e pareceres: o professor escreve para o aluno que lhe concedeu o compartilhamento; o aluno vê os
próprios, e quem tem o compartilhamento vê os dele, com `kendoca_id`. Dojo de que a pessoa não participa responde 404
(`nao-encontrado`); no próprio dojo, sem o papel ou sem o compartilhamento, 403 (`sem-permissao`).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, StringConstraints

from senpai_backend.analises.servico import LIMITE_PADRAO
from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import ServicoEnsino, conferir_origem
from senpai_backend.api.erros import documentar
from senpai_backend.api.rotas.analises import Antes, KendocaId, Limite, erros_analises
from senpai_backend.ensino.servico import ComAutor
from senpai_backend.models.dominio import TEXT_MAX, TITLE_MAX, Atividade, Meta, Parecer

router = APIRouter(prefix=f"{PREFIXO}/dojos", tags=["ensino"], dependencies=[Depends(conferir_origem)])

Titulo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=TITLE_MAX)]
Texto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=TEXT_MAX)]
SituacaoMeta = Literal["aberta", "concluida", "cancelada"]
TipoParecer = Literal["avaliacao", "feedback"]


class NovaAtividade(BaseModel):
    titulo: Titulo
    descricao: Texto | None = None
    data: date | None = None


class AtividadeSaida(BaseModel):
    id: uuid.UUID
    titulo: str
    descricao: str | None
    data: date | None
    criada_por: uuid.UUID
    autor_nome: str
    criada_em: datetime
    cancelada_em: datetime | None


class NovaMeta(BaseModel):
    titulo: Titulo
    descricao: Texto | None = None
    prazo: date | None = None


class AlteracaoMeta(BaseModel):
    situacao: Literal["concluida", "cancelada"]


class MetaSaida(BaseModel):
    id: uuid.UUID
    kendoca_id: uuid.UUID
    professor_id: uuid.UUID
    professor_nome: str
    titulo: str
    descricao: str | None
    prazo: date | None
    situacao: SituacaoMeta
    criada_em: datetime
    encerrada_em: datetime | None


class NovoParecer(BaseModel):
    """`sessao_id` ou `analise_id`, opcionais e nunca os dois: uma sessão ou análise do próprio aluno."""

    tipo: TipoParecer
    texto: Texto
    sessao_id: uuid.UUID | None = None
    analise_id: uuid.UUID | None = None


class ParecerSaida(BaseModel):
    id: uuid.UUID
    kendoca_id: uuid.UUID
    autor_id: uuid.UUID
    autor_nome: str
    tipo: TipoParecer
    texto: str
    sessao_id: uuid.UUID | None
    analise_id: uuid.UUID | None
    criada_em: datetime


def _atividade(item: ComAutor) -> AtividadeSaida:
    a = item.registro
    assert isinstance(a, Atividade)
    return AtividadeSaida(
        id=a.id,
        titulo=a.titulo,
        descricao=a.descricao,
        data=a.data,
        criada_por=a.criada_por,
        autor_nome=item.autor_nome,
        criada_em=a.criada_em,
        cancelada_em=a.cancelada_em,
    )


def _meta(item: ComAutor) -> MetaSaida:
    m = item.registro
    assert isinstance(m, Meta)
    return MetaSaida(
        id=m.id,
        kendoca_id=m.kendoca_id,
        professor_id=m.professor_id,
        professor_nome=item.autor_nome,
        titulo=m.titulo,
        descricao=m.descricao,
        prazo=m.prazo,
        situacao=m.situacao,  # type: ignore[arg-type]
        criada_em=m.criada_em,
        encerrada_em=m.encerrada_em,
    )


def _parecer(item: ComAutor) -> ParecerSaida:
    p = item.registro
    assert isinstance(p, Parecer)
    return ParecerSaida(
        id=p.id,
        kendoca_id=p.kendoca_id,
        autor_id=p.autor_id,
        autor_nome=item.autor_nome,
        tipo=p.tipo,  # type: ignore[arg-type]
        texto=p.texto,
        sessao_id=p.sessao_id,
        analise_id=p.analise_id,
        criada_em=p.criada_em,
    )


# --- Atividades ---------------------------------------------------------------------------------------------


@router.post(
    "/{dojo_id}/atividades",
    status_code=201,
    summary="Cria uma atividade do dojo (professor e gestor)",
    responses=erros_analises(),
)
def criar_atividade(dojo_id: uuid.UUID, dados: NovaAtividade, servico: ServicoEnsino) -> AtividadeSaida:
    return _atividade(servico.criar_atividade(dojo_id, dados.titulo, dados.descricao, dados.data))


@router.get(
    "/{dojo_id}/atividades",
    summary="As atividades do dojo, canceladas inclusive, da mais nova para a mais antiga (membros ativos)",
    responses=erros_analises(),
)
def atividades(
    dojo_id: uuid.UUID, servico: ServicoEnsino, limite: Limite = LIMITE_PADRAO, antes: Antes = None
) -> list[AtividadeSaida]:
    return [_atividade(item) for item in servico.atividades(dojo_id, limite, antes)]


@router.delete(
    "/{dojo_id}/atividades/{atividade_id}",
    status_code=204,
    summary="Cancela a atividade sem apagá-la (quem criou, ou um gestor)",
    responses=erros_analises(documentar(409, "atividade-cancelada")),
)
def cancelar_atividade(dojo_id: uuid.UUID, atividade_id: uuid.UUID, servico: ServicoEnsino) -> None:
    servico.cancelar_atividade(dojo_id, atividade_id)


# --- Metas --------------------------------------------------------------------------------------------------


@router.post(
    "/{dojo_id}/kendocas/{kendoca_id}/metas",
    status_code=201,
    summary="O professor cria uma meta para o aluno que compartilhou com ele",
    responses=erros_analises(),
)
def criar_meta(dojo_id: uuid.UUID, kendoca_id: uuid.UUID, dados: NovaMeta, servico: ServicoEnsino) -> MetaSaida:
    return _meta(servico.criar_meta(dojo_id, kendoca_id, dados.titulo, dados.descricao, dados.prazo))


@router.get(
    "/{dojo_id}/metas",
    summary="As próprias metas, ou as do aluno que compartilhou (`kendoca_id`), da mais nova para a mais antiga",
    responses=erros_analises(),
)
def metas(dojo_id: uuid.UUID, servico: ServicoEnsino, kendoca_id: KendocaId = None) -> list[MetaSaida]:
    return [_meta(item) for item in servico.metas(dojo_id, kendoca_id)]


@router.patch(
    "/{dojo_id}/metas/{meta_id}",
    summary="O professor que criou conclui ou cancela a meta, enquanto o compartilhamento valer",
    responses=erros_analises(documentar(409, "meta-encerrada")),
)
def alterar_meta(dojo_id: uuid.UUID, meta_id: uuid.UUID, dados: AlteracaoMeta, servico: ServicoEnsino) -> MetaSaida:
    return _meta(servico.alterar_meta(dojo_id, meta_id, dados.situacao))


# --- Pareceres ----------------------------------------------------------------------------------------------


@router.post(
    "/{dojo_id}/kendocas/{kendoca_id}/pareceres",
    status_code=201,
    summary="O professor escreve uma avaliação ou um feedback para o aluno que compartilhou com ele; não se altera",
    responses=erros_analises(documentar(422, "ligacao-invalida", "entrada-invalida")),
)
def criar_parecer(
    dojo_id: uuid.UUID, kendoca_id: uuid.UUID, dados: NovoParecer, servico: ServicoEnsino
) -> ParecerSaida:
    return _parecer(
        servico.criar_parecer(dojo_id, kendoca_id, dados.tipo, dados.texto, dados.sessao_id, dados.analise_id)
    )


@router.get(
    "/{dojo_id}/pareceres",
    summary="Os próprios pareceres, ou os do aluno que compartilhou (`kendoca_id`), do mais novo para o mais antigo",
    responses=erros_analises(),
)
def pareceres(
    dojo_id: uuid.UUID,
    servico: ServicoEnsino,
    limite: Limite = LIMITE_PADRAO,
    antes: Antes = None,
    kendoca_id: KendocaId = None,
) -> list[ParecerSaida]:
    return [_parecer(item) for item in servico.pareceres(dojo_id, kendoca_id, limite, antes)]
