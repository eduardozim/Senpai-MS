"""Celulares confiáveis da própria conta (#287; proposta A6; ADR 0011, adendo).

- `POST /api/v1/me/celulares`: só o app, numa sessão aberta com o código do autenticador há no máximo 10 minutos.
- `GET /api/v1/me/celulares`: a lista para o site, sem a chave pública.
- `DELETE /api/v1/me/celulares/{celular_id}`: pelo site ou pelo app. As outras sessões ligadas ao celular terminam; a
  que fez o pedido continua.

Entrar com o celular fica em `/api/v1/auth/mfa/celular` (`rotas/auth.py`).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import AfterValidator, BaseModel, Field

from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import Autenticado, Servico, cliente_mobile, conferir_origem
from senpai_backend.api.erros import ProblemaHTTP, documentar

router = APIRouter(prefix=f"{PREFIXO}/me/celulares", tags=["identidade"], dependencies=[Depends(conferir_origem)])


def _nome(texto: str) -> str:
    limpo = texto.strip()
    if not limpo or not limpo.isprintable():
        raise ValueError("nome inválido")
    return limpo


class NovoCelular(BaseModel):
    nome: Annotated[str, Field(min_length=1, max_length=60), AfterValidator(_nome)] = Field(
        description="Escolhido pela pessoa, ou o modelo do aparelho; sem quebras de linha"
    )
    chave_publica: str = Field(max_length=200, description="EC P-256 em SubjectPublicKeyInfo (DER), em base64")
    assinatura: str = Field(max_length=200, description="ECDSA com SHA-256 do texto de registro, em DER e base64")
    substitui_id: uuid.UUID | None = Field(
        default=None, description="Remove, na mesma operação, este registro anterior; ignorado se não valer"
    )


class CelularRegistrado(BaseModel):
    id: uuid.UUID
    nome: str
    criado_em: datetime
    expira_em: datetime


class CelularSaida(CelularRegistrado):
    ultimo_uso_em: datetime | None


_ERROS = (
    documentar(400, "credencial-ambigua")
    | documentar(401, "nao-autenticado", "sessao-expirada")
    | documentar(503, "identidade-nao-configurada", "banco-nao-configurado")
)


def _so_no_app(request: Request, _: Autenticado) -> None:
    """Depois da autenticação: sem sessão, a resposta continua 401."""
    if not cliente_mobile(request):
        raise ProblemaHTTP(403, "so-no-app")


@router.post(
    "",
    status_code=201,
    summary="O app registra o celular para entrar com a senha e a digital por 30 dias",
    dependencies=[Depends(_so_no_app)],
    responses=_ERROS
    | documentar(403, "so-no-app", "confirmacao-antiga", "conta-suspensa", "origem-recusada")
    | documentar(409, "limite-de-celulares")
    | documentar(422, "entrada-invalida"),
)
def registrar(dados: NovoCelular, auth: Autenticado, identidade: Servico) -> CelularRegistrado:
    celular = identidade.registrar_celular(auth, dados.nome, dados.chave_publica, dados.assinatura, dados.substitui_id)
    return CelularRegistrado.model_validate(celular, from_attributes=True)


@router.get(
    "",
    summary="Os celulares confiáveis da própria conta, só os que ainda valem",
    responses=_ERROS | documentar(403, "conta-suspensa"),
)
def listar(auth: Autenticado, identidade: Servico) -> list[CelularSaida]:
    return [CelularSaida.model_validate(c, from_attributes=True) for c in identidade.celulares(auth)]


@router.delete(
    "/{celular_id}",
    status_code=204,
    summary="Remove um celular da própria conta e encerra as outras sessões ligadas a ele",
    responses=_ERROS | documentar(403, "conta-suspensa", "origem-recusada") | documentar(404, "celular-nao-encontrado"),
)
def remover(celular_id: uuid.UUID, auth: Autenticado, identidade: Servico) -> None:
    identidade.remover_celular(auth, celular_id)
