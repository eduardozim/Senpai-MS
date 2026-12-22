"""Rotas da IA da preparação física (SenpAI Mobile A3 + A4, Senpai_Mobile_Android#3; ADR 0013).

- `/me/preparacao/fotos`: a foto da ficha, em três passos como os vídeos (declarar, `PUT` na URL de envio, concluir).
- `/me/preparacao/ia/fichas` e `/me/preparacao/ia/leituras`: criam a tarefa (202), com `Idempotency-Key`. O contrato do
  pedido e do resultado é o v1 do app (`senpai_backend.preparacao.ia.esquemas`).
- `/me/tarefas/{id}`: a situação e o resultado (24 h) da própria tarefa de IA; cancelar.

Só a própria pessoa, adulta e com o consentimento `preparacao-ia` vigente. Sem provedor configurado, a IA responde
`503 ia-indisponivel`.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Response
from pydantic import BaseModel, Field

from senpai_backend.analises.erros import ErroAnalise
from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import ServicoFotos, ServicoTarefasIa, conferir_origem
from senpai_backend.api.erros import documentar
from senpai_backend.api.rotas.analises import Chave, erros_analises
from senpai_backend.api.rotas.sessoes import Sha256, UrlSaida, url_saida
from senpai_backend.models.dominio import PreparacaoFoto, Tarefa
from senpai_backend.preparacao.ia.esquemas import PedidoFicha, PedidoLeitura

router = APIRouter(prefix=PREFIXO, tags=["preparacao"], dependencies=[Depends(conferir_origem)])

TipoTarefa = Literal["ia-ficha", "ia-leitura"]
Situacao = Literal["pendente", "executando", "concluida", "falhou", "cancelada"]
TipoFoto = Literal["image/jpeg", "image/png", "image/webp"]
_FALHAS_IA = ", ".join(
    f"`{c}`" for c in ("consentimento-ausente", "termo-desatualizado", "ia-resposta-invalida", "foto-indisponivel")
)

_ADULTO = documentar(403, "consentimento-do-responsavel", "consentimento-ausente", "conta-suspensa", "origem-recusada")
_TERMO = documentar(409, "termo-desatualizado")


# --- Fotos -------------------------------------------------------------------------------------------------------


class NovaFoto(BaseModel):
    sha256: Sha256
    tamanho_bytes: Annotated[int, Field(gt=0)]
    tipo_midia: TipoFoto


class FotoSaida(BaseModel):
    id: uuid.UUID
    situacao: Literal["pendente", "enviada", "apagada", "expirada"]


class FotoDeclarada(BaseModel):
    foto: FotoSaida
    envio: UrlSaida


def _foto(f: PreparacaoFoto) -> FotoSaida:
    return FotoSaida(id=f.id, situacao=f.situacao)  # type: ignore[arg-type]


@router.post(
    "/me/preparacao/fotos",
    status_code=201,
    summary="Declara a foto da ficha (SHA-256, tamanho, tipo) e devolve a URL de envio (PUT, 15 minutos)",
    responses=erros_analises(
        _ADULTO, _TERMO, documentar(413, "objeto-grande"), documentar(503, "armazenamento-nao-configurado")
    ),
)
def declarar_foto(dados: NovaFoto, servico: ServicoFotos) -> FotoDeclarada:
    envio = servico.declarar(dados.sha256, dados.tamanho_bytes, dados.tipo_midia)
    return FotoDeclarada(foto=_foto(envio.foto), envio=url_saida(envio.url))


@router.post(
    "/me/preparacao/fotos/{foto_id}/concluir",
    summary="Confere o arquivo enviado (tamanho e SHA-256) e deixa a foto pronta para uma leitura",
    responses=erros_analises(
        documentar(409, "foto-nao-enviada", "foto-indisponivel"),
        documentar(422, "objeto-divergente", "entrada-invalida"),
        documentar(503, "armazenamento-nao-configurado"),
    ),
)
def concluir_foto(foto_id: uuid.UUID, servico: ServicoFotos) -> FotoSaida:
    return _foto(servico.concluir(foto_id))


# --- Tarefas -----------------------------------------------------------------------------------------------------


class TarefaIaSaida(BaseModel):
    id: uuid.UUID
    tipo: TipoTarefa
    situacao: Situacao
    erro: str | None = Field(description=f"Código da falha, quando `falhou`: {_FALHAS_IA} ou `tentativas-esgotadas`")
    resultado: dict[str, Any] | None = Field(
        description="A resposta validada da IA, quando `concluida`; apagada 24 h depois"
    )
    criada_em: datetime
    concluida_em: datetime | None


def _tarefa(t: Tarefa) -> TarefaIaSaida:
    return TarefaIaSaida(
        id=t.id,
        tipo=t.tipo,  # type: ignore[arg-type]
        situacao=t.situacao,  # type: ignore[arg-type]
        erro=t.erro,
        resultado=t.resultado,
        criada_em=t.criada_em,
        concluida_em=t.concluida_em,
    )


_PEDIDO = erros_analises(
    {200: {"description": "Pedido repetido: a mesma tarefa de antes"}},
    _ADULTO,
    documentar(409, "idempotencia-conflito", "termo-desatualizado"),
    documentar(428, "chave-idempotencia-ausente"),
    documentar(429, "fila-cheia"),
    documentar(503, "ia-indisponivel"),
)


def _criar(
    servico: ServicoTarefasIa, response: Response, tipo: str, pedido: dict[str, Any], chave: str | None
) -> TarefaIaSaida:
    if chave is None:
        raise ErroAnalise("chave-idempotencia-ausente")
    tarefa, criada = servico.criar(tipo, pedido, chave)
    if not criada:
        response.status_code = 200
    return _tarefa(tarefa)


@router.post(
    "/me/preparacao/ia/fichas",
    status_code=202,
    summary="Pede uma ficha de treino à IA (exige Idempotency-Key); o resultado sai em GET /me/tarefas/{id}",
    responses=_PEDIDO,
)
def gerar_ficha(
    dados: PedidoFicha,
    servico: ServicoTarefasIa,
    response: Response,
    chave: Annotated[Chave | None, Header(alias="Idempotency-Key")] = None,
) -> TarefaIaSaida:
    return _criar(servico, response, "ia-ficha", dados.model_dump(mode="json"), chave)


@router.post(
    "/me/preparacao/ia/leituras",
    status_code=202,
    summary="Pede a leitura da foto de uma ficha à IA (exige Idempotency-Key); a foto é apagada depois",
    responses={**_PEDIDO, **documentar(409, "idempotencia-conflito", "termo-desatualizado", "foto-indisponivel")},
)
def ler_ficha(
    dados: PedidoLeitura,
    servico: ServicoTarefasIa,
    response: Response,
    chave: Annotated[Chave | None, Header(alias="Idempotency-Key")] = None,
) -> TarefaIaSaida:
    return _criar(servico, response, "ia-leitura", dados.model_dump(mode="json"), chave)


@router.get(
    "/me/tarefas/{tarefa_id}",
    summary="Situação e resultado da própria tarefa de IA",
    responses=erros_analises(),
)
def ver_tarefa(tarefa_id: uuid.UUID, servico: ServicoTarefasIa) -> TarefaIaSaida:
    return _tarefa(servico.ver(tarefa_id))


@router.post(
    "/me/tarefas/{tarefa_id}/cancelar",
    summary="Cancela a própria tarefa de IA: pendente, na hora; em execução, antes de chamar a IA ou de gravar",
    responses=erros_analises(documentar(409, "tarefa-encerrada")),
)
def cancelar_tarefa(tarefa_id: uuid.UUID, servico: ServicoTarefasIa) -> TarefaIaSaida:
    return _tarefa(servico.cancelar(tarefa_id))
