"""Exportação dos dados e exclusão da conta (F06-07c2, #118; decisões T8 e T10).

- `/api/v1/me/exportacao` e `/api/v1/me/exportacoes`: a pessoa pede a exportação dos próprios dados (ZIP com JSON; com
  `incluir_midia`, também os vídeos e os keypoints), acompanha e baixa por uma URL de 5 minutos. O arquivo vale 7 dias.
- `POST /api/v1/me/exclusao`: com a senha e o código do MFA de novo, agenda a exclusão da conta para daqui a 7 dias. A
  conta fica bloqueada na hora e a sessão termina; o link do e-mail cancela (`POST /api/v1/auth/exclusao/cancelar`).
- `POST /api/v1/me/mfa/reiniciar` (MFA-2, #164): com a senha e o código do MFA de novo, apaga o segredo e os códigos
  de recuperação e encerra as sessões; no próximo login a pessoa configura o MFA outra vez.
- `/api/v1/responsaveis/menores/{id}/...`: o responsável faz o mesmo pelo menor, com a própria senha e o próprio MFA.

Menor que não é da pessoa responde 404 (`nao-encontrado`). Quem é o único gestor ativo de um dojo não pede a exclusão
(409, `ultimo-gestor`): antes, outra pessoa precisa assumir a gestão.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import (
    Autenticado,
    Servico,
    ServicoExportacoes,
    ServicoPrivacidade,
    apagar_cookie,
    conferir_origem,
)
from senpai_backend.api.erros import documentar
from senpai_backend.api.rotas.analises import erros_analises
from senpai_backend.api.rotas.sessoes import UrlSaida, url_saida
from senpai_backend.privacidade.conta import DetalheExportacao

router = APIRouter(prefix=PREFIXO, tags=["privacidade"], dependencies=[Depends(conferir_origem)])

SituacaoTarefa = Literal["pendente", "executando", "concluida", "falhou", "cancelada"]


class PedidoExportacao(BaseModel):
    incluir_midia: bool = Field(default=False, description="Inclui os vídeos e os keypoints, decifrados, no ZIP")


class ExportacaoSaida(BaseModel):
    id: uuid.UUID
    situacao: SituacaoTarefa
    erro: str | None = Field(description="Código da falha, quando `falhou`")
    incluir_midia: bool
    criada_em: datetime
    concluida_em: datetime | None
    expira_em: datetime | None
    tamanho_bytes: int | None
    sha256: str | None = Field(description="SHA-256 do ZIP")
    disponivel: bool = Field(description="Pronta e dentro do prazo: GET .../url entrega o link")


class Reautenticacao(BaseModel):
    senha: str = Field(max_length=256)
    codigo: str = Field(min_length=1, max_length=64, description="Código do aplicativo ou um código de recuperação")


class ExclusaoAgendada(BaseModel):
    status: Literal["exclusao-agendada"]
    executar_em: datetime


def _saida(d: DetalheExportacao, agora: datetime) -> ExportacaoSaida:
    e = d.exportacao
    return ExportacaoSaida(
        id=e.id,
        situacao=d.situacao,  # type: ignore[arg-type]
        erro=d.erro,
        incluir_midia=e.incluir_midia,
        criada_em=e.criada_em,
        concluida_em=e.concluida_em,
        expira_em=e.expira_em,
        tamanho_bytes=e.tamanho_bytes,
        sha256=e.sha256,
        disponivel=e.storage_ref is not None and e.expira_em is not None and e.expira_em > agora,
    )


def _agora(request: Request) -> datetime:
    agora: datetime = request.app.state.relogio()
    return agora


_EXPORTACAO = erros_analises(documentar(409, "exportacao-em-andamento"))
_URL = erros_analises(documentar(409, "exportacao-indisponivel"))
_EXCLUSAO = erros_analises(
    documentar(403, "reautenticacao-invalida", "sem-permissao", "conta-suspensa", "origem-recusada"),
    documentar(409, "exclusao-em-andamento", "ultimo-gestor"),
    documentar(429, "muitas-tentativas"),
)
_MFA = {
    **documentar(401, "nao-autenticado", "sessao-expirada"),
    **documentar(403, "reautenticacao-invalida", "conta-suspensa", "origem-recusada"),
    **documentar(409, "mfa-nao-configurado"),
    **documentar(422, "entrada-invalida"),
    **documentar(429, "muitas-tentativas"),
    **documentar(503, "identidade-nao-configurada", "banco-nao-configurado"),
}


# --- A própria conta ---------------------------------------------------------------------------------------------


@router.post(
    "/me/exportacao",
    status_code=202,
    summary="Pede a exportação dos próprios dados (ZIP, pronto em alguns minutos, válido por 7 dias)",
    responses=_EXPORTACAO,
)
def exportar(dados: PedidoExportacao, request: Request, servico: ServicoExportacoes) -> ExportacaoSaida:
    return _saida(servico.pedir(dados.incluir_midia), _agora(request))


@router.get("/me/exportacoes", summary="As últimas exportações pedidas", responses=erros_analises())
def exportacoes(request: Request, servico: ServicoExportacoes) -> list[ExportacaoSaida]:
    agora = _agora(request)
    return [_saida(d, agora) for d in servico.listar()]


@router.get(
    "/me/exportacoes/{exportacao_id}/url",
    summary="URL de download do ZIP (GET, 5 minutos)",
    responses=_URL,
)
def url_exportacao(exportacao_id: uuid.UUID, servico: ServicoExportacoes) -> UrlSaida:
    return url_saida(servico.url(exportacao_id))


@router.post(
    "/me/exclusao",
    status_code=202,
    summary="Agenda a exclusão da conta para daqui a 7 dias; exige senha e MFA e encerra as sessões",
    responses=_EXCLUSAO,
)
def excluir(dados: Reautenticacao, response: Response, auth: Autenticado, identidade: Servico) -> ExclusaoAgendada:
    executar_em = identidade.pedir_exclusao(auth, dados.senha, dados.codigo, auth.usuario)
    apagar_cookie(response)
    return ExclusaoAgendada(status="exclusao-agendada", executar_em=executar_em)


@router.post(
    "/me/mfa/reiniciar",
    status_code=204,
    summary="Reinicia o próprio MFA; exige senha e MFA, encerra as sessões e pede nova configuração no próximo login",
    responses=_MFA,
)
def reiniciar_mfa(dados: Reautenticacao, response: Response, auth: Autenticado, identidade: Servico) -> None:
    identidade.reiniciar_mfa(auth, dados.senha, dados.codigo)
    apagar_cookie(response)


# --- Pelo menor --------------------------------------------------------------------------------------------------


@router.post(
    "/responsaveis/menores/{menor_id}/exportacao",
    status_code=202,
    summary="Pede a exportação dos dados do menor",
    responses=_EXPORTACAO,
)
def exportar_menor(
    menor_id: uuid.UUID, dados: PedidoExportacao, request: Request, servico: ServicoExportacoes
) -> ExportacaoSaida:
    return _saida(servico.pedir(dados.incluir_midia, menor_id), _agora(request))


@router.get(
    "/responsaveis/menores/{menor_id}/exportacoes",
    summary="As últimas exportações pedidas para o menor",
    responses=erros_analises(),
)
def exportacoes_menor(menor_id: uuid.UUID, request: Request, servico: ServicoExportacoes) -> list[ExportacaoSaida]:
    agora = _agora(request)
    return [_saida(d, agora) for d in servico.listar(menor_id)]


@router.get(
    "/responsaveis/menores/{menor_id}/exportacoes/{exportacao_id}/url",
    summary="URL de download do ZIP do menor (GET, 5 minutos)",
    responses=_URL,
)
def url_exportacao_menor(menor_id: uuid.UUID, exportacao_id: uuid.UUID, servico: ServicoExportacoes) -> UrlSaida:
    return url_saida(servico.url(exportacao_id, menor_id))


@router.post(
    "/responsaveis/menores/{menor_id}/exclusao",
    status_code=202,
    summary="Agenda a exclusão da conta do menor; exige a senha e o MFA do responsável",
    responses=_EXCLUSAO,
)
def excluir_menor(
    menor_id: uuid.UUID,
    dados: Reautenticacao,
    auth: Autenticado,
    identidade: Servico,
    privacidade: ServicoPrivacidade,
) -> ExclusaoAgendada:
    menor = privacidade.menor_tutelado(menor_id)
    executar_em = identidade.pedir_exclusao(auth, dados.senha, dados.codigo, menor)
    return ExclusaoAgendada(status="exclusao-agendada", executar_em=executar_em)
