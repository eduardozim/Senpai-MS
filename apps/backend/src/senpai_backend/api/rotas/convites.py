"""Aceite de convite em `/api/v1/convites/aceitar` (F06-04, #110; decisão Q6).

O token do link não diz o dojo. Só a conta com o e-mail do convite aceita, com a sessão completa (MFA).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import ServicoDojos, conferir_origem
from senpai_backend.api.erros import documentar
from senpai_backend.api.rotas.auth import TokenEntrada
from senpai_backend.api.rotas.dojos import VinculoSaida, meu_vinculo_saida

router = APIRouter(prefix=f"{PREFIXO}/convites", tags=["dojos"], dependencies=[Depends(conferir_origem)])


@router.post(
    "/aceitar",
    summary="Aceita o convite e cria o vínculo ativo",
    responses={
        **documentar(400, "convite-invalido"),
        **documentar(401, "nao-autenticado", "sessao-expirada"),
        **documentar(403, "convite-outro-email", "conta-suspensa", "origem-recusada"),
        **documentar(409, "ja-vinculado", "kendoca-ja-vinculado"),
        **documentar(422, "entrada-invalida"),
        **documentar(503, "identidade-nao-configurada", "banco-nao-configurado"),
    },
)
def aceitar(dados: TokenEntrada, servico: ServicoDojos) -> VinculoSaida:
    return meu_vinculo_saida(servico.aceitar(dados.token))
