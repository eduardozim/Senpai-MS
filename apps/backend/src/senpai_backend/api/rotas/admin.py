"""Administração da plataforma em `/api/v1/admin` (F06-08b, #126; decisões U7 e V1 a V5).

Só o administrador da plataforma, com a sessão completa (com MFA); qualquer outra conta recebe 403
(`sem-permissao`). A lista de dojos traz só metadados e contagens. A suspensão e a reativação usam o ID da conta, que
o administrador vê na lista de membros de cada dojo; ninguém suspende a si mesmo nem outro administrador pela API
(isso só pela linha de comando). O reinício do MFA (MFA-2, #164) segue as mesmas recusas.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import ServicoAdministracao, conferir_origem
from senpai_backend.api.erros import documentar
from senpai_backend.models.dominio import Usuario

router = APIRouter(prefix=f"{PREFIXO}/admin", tags=["administracao"], dependencies=[Depends(conferir_origem)])

LIMITE_PADRAO = 50
LIMITE_MAXIMO = 100
Motivo = Literal["seguranca", "uso_indevido", "pedido_do_titular"]


def _erros(*itens: dict[int | str, dict[str, object]]) -> dict[int | str, dict[str, object]]:
    respostas: dict[int | str, dict[str, object]] = {}
    for item in (
        documentar(401, "nao-autenticado", "sessao-expirada"),
        documentar(403, "sem-permissao", "conta-suspensa", "origem-recusada"),
        documentar(422, "entrada-invalida"),
        documentar(503, "identidade-nao-configurada", "banco-nao-configurado"),
        *itens,
    ):
        respostas.update(item)
    return respostas


class DojoPlataformaSaida(BaseModel):
    id: uuid.UUID
    nome: str
    criado_em: datetime
    gestores: int = Field(description="Vínculos ativos de gestor")
    professores: int
    kendocas: int
    convites_pendentes: int


class NovaSuspensao(BaseModel):
    motivo: Motivo = Field(description="Lista fechada, sem texto livre")


class ContaSaida(BaseModel):
    id: uuid.UUID
    situacao: str


def _conta(usuario: Usuario) -> ContaSaida:
    return ContaSaida(id=usuario.id, situacao=usuario.situacao)


@router.get("/dojos", summary="Dojos da plataforma, só com metadados e contagens (administrador)", responses=_erros())
def dojos(
    servico: ServicoAdministracao,
    limite: Annotated[int, Query(ge=1, le=LIMITE_MAXIMO)] = LIMITE_PADRAO,
    antes: Annotated[
        datetime | None, Query(description="Pagina: o `criado_em` do último item da página anterior")
    ] = None,
    antes_id: Annotated[uuid.UUID | None, Query(description="Pagina: o `id` do último item da página anterior")] = None,
) -> list[DojoPlataformaSaida]:
    return [DojoPlataformaSaida(**vars(d)) for d in servico.dojos(antes, antes_id, limite)]


@router.post(
    "/usuarios/{usuario_id}/suspender",
    summary="Suspende uma conta ativa e encerra as sessões dela (administrador)",
    responses=_erros(documentar(404, "nao-encontrado"), documentar(409, "situacao-incompativel")),
)
def suspender(usuario_id: uuid.UUID, dados: NovaSuspensao, servico: ServicoAdministracao) -> ContaSaida:
    return _conta(servico.suspender(usuario_id, dados.motivo))


@router.post(
    "/usuarios/{usuario_id}/reativar",
    summary="Reativa uma conta suspensa pela administração (administrador)",
    responses=_erros(documentar(404, "nao-encontrado"), documentar(409, "situacao-incompativel")),
)
def reativar(usuario_id: uuid.UUID, servico: ServicoAdministracao) -> ContaSaida:
    return _conta(servico.reativar(usuario_id))


@router.post(
    "/usuarios/{usuario_id}/mfa/reiniciar",
    status_code=204,
    summary="Reinicia o MFA de uma conta e encerra as sessões dela; a pessoa configura de novo (administrador)",
    responses=_erros(documentar(404, "nao-encontrado"), documentar(409, "mfa-nao-configurado")),
)
def reiniciar_mfa(usuario_id: uuid.UUID, servico: ServicoAdministracao) -> None:
    servico.reiniciar_mfa(usuario_id)
