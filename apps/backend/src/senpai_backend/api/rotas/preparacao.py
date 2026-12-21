"""Rotas da preparação física do usuário (SenpAI Mobile A2, Senpai_Mobile_Android#2; ADR 0012).

- `/me/consentimentos`: consentimentos pessoais, fora de dojo (`preparacao-ia`). O termo vem de `GET /termos`.
- `/me/preparacao/backup`: o documento `senpai.treino` do app, com controle de versão. A versão é opaca (texto) e volta
  no `ETag`; o primeiro envio usa `If-None-Match: *`, os seguintes `If-Match: "<versao>"`.

Só a própria pessoa: não há rota para ver os dados de outra. O menor não concede nem grava backup por enquanto (A2b).
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Request, Response
from pydantic import BaseModel, Field

from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import (
    ServicoBackups,
    ServicoConsentimentosPessoais,
    conferir_origem,
    corpo_em_trechos,
)
from senpai_backend.api.erros import ProblemaHTTP, documentar
from senpai_backend.api.rotas.analises import erros_analises
from senpai_backend.models.dominio import TERM_VERSION_MAX, Consentimento, PreparacaoBackup
from senpai_backend.preparacao.erros import ErroPreparacao
from senpai_backend.preparacao.servico import validar

router = APIRouter(prefix=PREFIXO, dependencies=[Depends(conferir_origem)])

FinalidadePessoal = Literal["preparacao-ia"]
_MB = 1024 * 1024
_ETAG = re.compile(r'^"([1-9][0-9]{0,9})"$')


# --- Consentimentos pessoais -------------------------------------------------------------------------------------


class NovoConsentimentoPessoal(BaseModel):
    finalidade: FinalidadePessoal
    versao_termo: Annotated[str, Field(min_length=1, max_length=TERM_VERSION_MAX)] = Field(
        description="A versão vigente do termo, como em GET /api/v1/termos"
    )


class ConsentimentoPessoalSaida(BaseModel):
    id: uuid.UUID
    finalidade: FinalidadePessoal
    versao_termo: str
    concedido_em: datetime
    revogado_em: datetime | None


def _consentimento(c: Consentimento) -> ConsentimentoPessoalSaida:
    return ConsentimentoPessoalSaida(
        id=c.id,
        finalidade=c.finalidade,  # type: ignore[arg-type]
        versao_termo=c.versao_termo,
        concedido_em=c.concedido_em,
        revogado_em=c.revogado_em,
    )


_DO_RESPONSAVEL = documentar(403, "consentimento-do-responsavel", "conta-suspensa", "origem-recusada")


@router.get(
    "/me/consentimentos",
    tags=["privacidade"],
    summary="Os próprios consentimentos pessoais (fora de dojo), vigentes e revogados",
    responses=erros_analises(),
)
def consentimentos(servico: ServicoConsentimentosPessoais) -> list[ConsentimentoPessoalSaida]:
    return [_consentimento(c) for c in servico.listar()]


@router.post(
    "/me/consentimentos",
    status_code=201,
    tags=["privacidade"],
    summary="Concede um consentimento pessoal; 200 se já havia um vigente na mesma versão",
    responses=erros_analises(_DO_RESPONSAVEL, documentar(409, "termo-desatualizado", "consentimento-conflito")),
)
def conceder(
    dados: NovoConsentimentoPessoal, response: Response, servico: ServicoConsentimentosPessoais
) -> ConsentimentoPessoalSaida:
    consentimento, novo = servico.conceder(dados.finalidade, dados.versao_termo)
    response.status_code = 201 if novo else 200
    return _consentimento(consentimento)


@router.delete(
    "/me/consentimentos/{consentimento_id}",
    status_code=204,
    tags=["privacidade"],
    summary="Revoga um consentimento pessoal; vale para os pedidos seguintes",
    responses=erros_analises(_DO_RESPONSAVEL, documentar(409, "consentimento-encerrado")),
)
def revogar(consentimento_id: uuid.UUID, servico: ServicoConsentimentosPessoais) -> None:
    servico.revogar(consentimento_id)


# --- Backup ------------------------------------------------------------------------------------------------------


class VersaoBackup(BaseModel):
    versao: str = Field(description="Opaca; volta no ETag e vai no If-Match do próximo envio")
    atualizado_em: datetime
    tamanho_bytes: int


class BackupSaida(VersaoBackup):
    documento: dict[str, Any] = Field(description="O backup `senpai.treino` do app, como foi enviado")


class BackupEntrada(BaseModel):
    documento: dict[str, Any] = Field(description="O backup `senpai.treino` (schemaVersion 1) do app")


def _versao(b: PreparacaoBackup) -> VersaoBackup:
    return VersaoBackup(versao=str(b.versao), atualizado_em=b.atualizado_em, tamanho_bytes=b.tamanho_bytes)


def _sem_cache(response: Response, versao: str) -> None:
    response.headers["ETag"] = f'"{versao}"'
    response.headers["Cache-Control"] = "no-store"


def _ler(request: Request, limite: int) -> bytes:
    """O corpo, sem passar do limite; o `Content-Length`, quando vem, recusa antes de ler."""
    declarado = request.headers.get("content-length", "")
    if declarado.isdigit() and int(declarado) > limite:
        raise ErroPreparacao("objeto-grande")
    partes: list[bytes] = []
    lido = 0
    for trecho in corpo_em_trechos(request):
        lido += len(trecho)
        if lido > limite:
            raise ErroPreparacao("objeto-grande")
        partes.append(trecho)
    return b"".join(partes)


def _condicao(if_match: str | None, if_none_match: str | None) -> int | None:
    """A versão esperada, ou nulo no primeiro envio. O `If-Match` vale primeiro (RFC 9110, 13.2.2)."""
    if if_match is not None:
        achado = _ETAG.match(if_match.strip())
        if achado is None:
            raise ErroPreparacao("versao-divergente")
        return int(achado.group(1))
    if if_none_match is not None and if_none_match.strip() == "*":
        return None
    raise ErroPreparacao("versao-ausente")


@router.get(
    "/me/preparacao/backup/versao",
    tags=["preparacao"],
    summary="A versão do backup na nuvem, sem o documento; 404 se ainda não há backup",
    responses=erros_analises(),
)
def versao_do_backup(response: Response, servico: ServicoBackups) -> VersaoBackup:
    saida = _versao(servico.atual())
    _sem_cache(response, saida.versao)
    return saida


@router.get(
    "/me/preparacao/backup",
    tags=["preparacao"],
    summary="O backup na nuvem, com o documento; 404 se ainda não há backup",
    responses=erros_analises(),
)
def baixar_backup(response: Response, servico: ServicoBackups) -> BackupSaida:
    backup = servico.atual()
    saida = BackupSaida(**_versao(backup).model_dump(), documento=backup.documento)
    _sem_cache(response, saida.versao)
    return saida


@router.put(
    "/me/preparacao/backup",
    tags=["preparacao"],
    summary="Grava o backup inteiro: If-None-Match: * no primeiro envio, If-Match com a versão nos seguintes",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": BackupEntrada.model_json_schema()}},
        }
    },
    responses=erros_analises(
        _DO_RESPONSAVEL,
        documentar(412, "versao-divergente"),
        documentar(413, "objeto-grande"),
        documentar(422, "entrada-invalida", "documento-invalido"),
        documentar(428, "versao-ausente"),
    ),
)
def gravar_backup(
    request: Request,
    response: Response,
    servico: ServicoBackups,
    if_match: Annotated[str | None, Header(description='"<versao>" do último backup que o aparelho conhece')] = None,
    if_none_match: Annotated[str | None, Header(description="* no primeiro envio")] = None,
) -> VersaoBackup:
    se_versao = _condicao(if_match, if_none_match)
    limite = request.app.state.config.backup_max_mb * _MB
    bruto = _ler(request, limite)
    try:
        corpo = json.loads(bruto)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ProblemaHTTP(422, "entrada-invalida") from None
    if not isinstance(corpo, dict) or set(corpo) != {"documento"}:
        raise ProblemaHTTP(422, "entrada-invalida")
    documento = validar(corpo["documento"])
    versao = servico.gravar(documento, len(bruto), se_versao)
    response.status_code = 201 if versao.versao == 1 else 200
    saida = VersaoBackup(
        versao=str(versao.versao), atualizado_em=versao.atualizado_em, tamanho_bytes=versao.tamanho_bytes
    )
    _sem_cache(response, saida.versao)
    return saida
