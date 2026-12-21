"""Termos, consentimentos e responsável pelo menor (F06-07c1, #118; decisões T6 e T7).

- `GET /api/v1/termos`: os termos vigentes, públicos. São rascunho, sem validação jurídica (N8).
- `/api/v1/dojos/{id}/consentimentos`: o kendoca adulto concede, lista e revoga os próprios. O menor só lista; quem
  concede e revoga por ele é o responsável.
- `/api/v1/responsaveis`: o responsável confirma o pedido, com uma conta adulta do e-mail indicado e a sessão completa
  (com MFA); depois vê o perfil, os vínculos ativos e os consentimentos do menor, e concede ou revoga.

Menor que não é da pessoa, ou que já atingiu a idade mínima, responde 404 (`nao-encontrado`). Nos dojos, valem as
regras da Q8: dojo de que a pessoa não participa, 404; no próprio dojo, sem o papel de kendoca, 403 (`sem-permissao`).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field

from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import ServicoPrivacidade, conferir_origem
from senpai_backend.api.erros import documentar
from senpai_backend.api.rotas.analises import erros_analises
from senpai_backend.models.dominio import TERM_VERSION_MAX, Consentimento, Usuario
from senpai_backend.privacidade import termos
from senpai_backend.privacidade.servico import DetalheMenor

router = APIRouter(prefix=PREFIXO, tags=["privacidade"], dependencies=[Depends(conferir_origem)])

Finalidade = Literal["servico", "treino"]
Versao = Annotated[str, Field(min_length=1, max_length=TERM_VERSION_MAX)]


class TermoSaida(BaseModel):
    chave: termos.Chave
    publico: termos.Publico
    versao: str
    titulo: str
    texto: str
    rascunho: bool = Field(description="Sem validação jurídica (N8)")


class NovoConsentimento(BaseModel):
    finalidade: Finalidade
    versao_termo: Versao = Field(description="A versão vigente do termo, como em GET /api/v1/termos")


class ConsentimentoSaida(BaseModel):
    id: uuid.UUID
    dojo_id: uuid.UUID
    finalidade: Finalidade
    versao_termo: str
    pelo_responsavel: bool = Field(description="Concedido pelo responsável legal, pelo menor")
    concedido_em: datetime
    revogado_em: datetime | None


class TokenResponsavel(BaseModel):
    token: str = Field(min_length=1, max_length=128)


class MenorSaida(BaseModel):
    id: uuid.UUID
    nome: str
    data_nascimento: date
    situacao: Literal["pendente_email", "pendente_responsavel", "ativa", "suspensa", "suspensa_responsavel"]


class VinculoMenorSaida(BaseModel):
    id: uuid.UUID
    dojo_id: uuid.UUID
    dojo_nome: str
    papel: Literal["gestor", "professor", "kendoca"]
    criado_em: datetime


class MenorDetalhe(MenorSaida):
    vinculos: list[VinculoMenorSaida]
    consentimentos: list[ConsentimentoSaida]


def _consentimento(c: Consentimento) -> ConsentimentoSaida:
    assert c.dojo_id is not None  # os pessoais (A2, Senpai_Mobile_Android#2) têm rota própria, em /me/consentimentos
    return ConsentimentoSaida(
        id=c.id,
        dojo_id=c.dojo_id,
        finalidade=c.finalidade,  # type: ignore[arg-type]
        versao_termo=c.versao_termo,
        pelo_responsavel=c.responsavel_id is not None,
        concedido_em=c.concedido_em,
        revogado_em=c.revogado_em,
    )


def _menor(u: Usuario) -> MenorSaida:
    return MenorSaida(id=u.id, nome=u.nome, data_nascimento=u.data_nascimento, situacao=u.situacao)  # type: ignore[arg-type]


def _detalhe(d: DetalheMenor) -> MenorDetalhe:
    return MenorDetalhe(
        **_menor(d.menor).model_dump(),
        vinculos=[
            VinculoMenorSaida(
                id=v.vinculo.id,
                dojo_id=v.vinculo.dojo_id,
                dojo_nome=v.dojo_nome,
                papel=v.vinculo.papel,  # type: ignore[arg-type]
                criado_em=v.vinculo.criado_em,
            )
            for v in d.vinculos
        ],
        consentimentos=[_consentimento(c) for c in d.consentimentos],
    )


def _status(response: Response, novo: bool) -> None:
    response.status_code = 201 if novo else 200


# --- Termos ----------------------------------------------------------------------------------------------------


@router.get("/termos", summary="Termos vigentes de consentimento e a declaração sobre terceiros (rascunho)")
def listar_termos() -> list[TermoSaida]:
    return [
        TermoSaida(
            chave=t.chave, publico=t.publico, versao=t.versao, titulo=t.titulo, texto=t.texto, rascunho=t.rascunho
        )
        for t in termos.TERMOS
    ]


# --- Consentimentos do titular -----------------------------------------------------------------------------------

_DO_RESPONSAVEL = documentar(403, "sem-permissao", "consentimento-do-responsavel", "conta-suspensa", "origem-recusada")


@router.post(
    "/dojos/{dojo_id}/consentimentos",
    status_code=201,
    summary="Concede um consentimento próprio; 200 se já havia um vigente na mesma versão",
    responses=erros_analises(_DO_RESPONSAVEL, documentar(409, "termo-desatualizado", "consentimento-conflito")),
)
def conceder(
    dojo_id: uuid.UUID, dados: NovoConsentimento, response: Response, servico: ServicoPrivacidade
) -> ConsentimentoSaida:
    consentimento, novo = servico.conceder(dojo_id, dados.finalidade, dados.versao_termo)
    _status(response, novo)
    return _consentimento(consentimento)


@router.get(
    "/dojos/{dojo_id}/consentimentos",
    summary="Os próprios consentimentos no dojo, vigentes e revogados",
    responses=erros_analises(),
)
def consentimentos(dojo_id: uuid.UUID, servico: ServicoPrivacidade) -> list[ConsentimentoSaida]:
    return [_consentimento(c) for c in servico.consentimentos(dojo_id)]


@router.delete(
    "/dojos/{dojo_id}/consentimentos/{consentimento_id}",
    status_code=204,
    summary="Revoga um consentimento próprio; vale para os envios seguintes",
    responses=erros_analises(_DO_RESPONSAVEL, documentar(409, "consentimento-encerrado")),
)
def revogar(dojo_id: uuid.UUID, consentimento_id: uuid.UUID, servico: ServicoPrivacidade) -> None:
    servico.revogar(dojo_id, consentimento_id)


# --- Responsável -----------------------------------------------------------------------------------------------

_RESPONSAVEL = documentar(403, "responsavel-menor", "responsavel-outro-email", "conta-suspensa", "origem-recusada")


@router.post(
    "/responsaveis/confirmar",
    summary="Confirma o pedido de responsável com o token do e-mail; exige conta adulta do e-mail indicado",
    responses=erros_analises(_RESPONSAVEL, documentar(400, "token-invalido")),
)
def confirmar(dados: TokenResponsavel, servico: ServicoPrivacidade) -> MenorSaida:
    return _menor(servico.confirmar_responsavel(dados.token))


@router.get(
    "/responsaveis/menores",
    summary="Os menores de quem a conta é responsável",
    responses=erros_analises(),
)
def menores(servico: ServicoPrivacidade) -> list[MenorSaida]:
    return [_menor(u) for u in servico.menores()]


@router.get(
    "/responsaveis/menores/{menor_id}",
    summary="Perfil, vínculos ativos e consentimentos do menor",
    responses=erros_analises(),
)
def menor(menor_id: uuid.UUID, servico: ServicoPrivacidade) -> MenorDetalhe:
    return _detalhe(servico.menor(menor_id))


@router.post(
    "/responsaveis/menores/{menor_id}/dojos/{dojo_id}/consentimentos",
    status_code=201,
    summary="Concede um consentimento pelo menor; o de serviço reativa a conta suspensa pela revogação",
    responses=erros_analises(documentar(409, "termo-desatualizado", "consentimento-conflito")),
)
def conceder_pelo_menor(
    menor_id: uuid.UUID, dojo_id: uuid.UUID, dados: NovoConsentimento, response: Response, servico: ServicoPrivacidade
) -> ConsentimentoSaida:
    consentimento, novo = servico.conceder_pelo_menor(menor_id, dojo_id, dados.finalidade, dados.versao_termo)
    _status(response, novo)
    return _consentimento(consentimento)


@router.delete(
    "/responsaveis/menores/{menor_id}/dojos/{dojo_id}/consentimentos/{consentimento_id}",
    status_code=204,
    summary="Revoga um consentimento do menor; o de serviço suspende a conta dele",
    responses=erros_analises(documentar(409, "consentimento-encerrado")),
)
def revogar_pelo_menor(
    menor_id: uuid.UUID, dojo_id: uuid.UUID, consentimento_id: uuid.UUID, servico: ServicoPrivacidade
) -> None:
    servico.revogar_pelo_menor(menor_id, dojo_id, consentimento_id)
