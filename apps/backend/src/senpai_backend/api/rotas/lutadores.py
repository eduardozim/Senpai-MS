"""Lutadores marcados e golpes sugeridos no laboratório de IA (F09 entrega 3, #310; decisões LO1 a LO4, LO7 e LO10).

Só o administrador da plataforma. O vídeo não passa por aqui: a tela o toca direto da pasta, e a API manda só as caixas
das pessoas, em frações da imagem.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import ServicoLutadores, conferir_origem
from senpai_backend.api.erros import documentar
from senpai_backend.api.rotas.laboratorio import _AUSENTE, _SEM_ARMAZENAMENTO, DURACAO_MAXIMA_MS, PEDACO_NUMERO_MAXIMO
from senpai_backend.api.rotas.laboratorio import _erros as _erros_do_laboratorio
from senpai_backend.laboratorio.lutadores import Acompanhamento
from senpai_backend.models.laboratorio import LabSugestao

router = APIRouter(prefix=f"{PREFIXO}/admin/laboratorio", tags=["laboratorio"], dependencies=[Depends(conferir_origem)])

Pessoa = Annotated[int, Field(ge=0, le=10_000)]
Dupla = tuple[int | None, int | None]
Tecnica = Literal["MEN", "KOTE", "DO", "TSUKI"]
MotivoDuvida = Literal["golpes-simultaneos", "troca-possivel", "lutador-perdido", "tecnica-indefinida"]
Caixa = tuple[float, float, float, float]


def _erros(*codigos: str, status: int = 409) -> dict[int | str, dict[str, object]]:
    return _erros_do_laboratorio(
        _AUSENTE,
        documentar(status, *codigos),
        documentar(503, *_SEM_ARMAZENAMENTO),
    )


_BLOQUEIOS = ("extracao-nao-concluida", "extracao-bloqueada", "poses-ilegiveis")


class TrechoSaida(BaseModel):
    ms: float = Field(description="Instante da marca")
    ate_ms: float = Field(description="Até onde os lutadores foram seguidos a partir dela")
    lutadores: Dupla = Field(description="As pessoas marcadas no quadro; nulo é o lutador que não aparece")
    perdidos: tuple[bool, bool] = Field(description="Quem se perdeu no fim do trecho")


class AcompanhamentoSaida(BaseModel):
    extracao_id: uuid.UUID
    situacao: Literal["andando", "perdido", "concluido"] = Field(
        description="`andando`: chame de novo; `perdido`: a pessoa precisa marcar de novo; `concluido`: chegou ao fim"
    )
    ate_ms: float
    perdidos: tuple[bool, bool]
    trechos: list[TrechoSaida]
    sugestoes_em: datetime | None = Field(description="Quando os golpes foram sugeridos; nulo se a trilha mudou depois")


class QuadroSaida(BaseModel):
    ms: float
    pessoas: list[Caixa] = Field(description="Esquerda, topo, direita e base de cada pessoa, em frações da imagem")
    lutadores: Dupla = Field(description="A posição de cada lutador em `pessoas`; nulo quando não foi visto")
    duvida: tuple[bool, bool] = Field(description="Se pode ter havido troca de pessoa neste quadro")


class QuadrosSaida(BaseModel):
    pedaco: int
    proximo_ms: float | None = Field(description="Onde começa o pedaço seguinte; nulo no último")
    quadros: list[QuadroSaida]


class MarcaEntrada(BaseModel):
    pedaco: int = Field(ge=0, le=PEDACO_NUMERO_MAXIMO)
    posicao: int = Field(ge=0, le=PEDACO_NUMERO_MAXIMO, description="Posição do quadro em `quadros`, a partir de 0")
    lutadores: tuple[Pessoa | None, Pessoa | None] = Field(
        description="Posição de cada lutador em `pessoas`; nulo se não aparece. Os dois nulos: ninguém daqui em diante"
    )


class SugestaoSaida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    lutador: Literal[1, 2]
    inicio_ms: float
    impacto_ms: float
    fim_ms: float
    tecnica: Tecnica | None = Field(description="Só uma sugestão, pela altura da mão; nulo quando não dá para dizer")
    motivos: list[MotivoDuvida] = Field(description="Por que merece dúvida; vazio quando nada foi notado")


def _saida(a: Acompanhamento) -> AcompanhamentoSaida:
    return AcompanhamentoSaida(
        extracao_id=a.extracao_id,
        situacao=a.situacao,
        ate_ms=a.ate_ms,
        perdidos=a.perdidos,
        trechos=[
            TrechoSaida(ms=t.ms, ate_ms=t.ate_ms, lutadores=t.lutadores, perdidos=t.perdidos) for t in a.trechos
        ],
        sugestoes_em=a.sugestoes_em,
    )


def _sugestoes(linhas: list[LabSugestao]) -> list[SugestaoSaida]:
    return [SugestaoSaida.model_validate(linha) for linha in linhas]


@router.get(
    "/acompanhamentos",
    summary="Acompanhamento dos lutadores de cada vídeo já marcado (administrador)",
    responses=_erros_do_laboratorio(documentar(503, *_SEM_ARMAZENAMENTO)),
)
def acompanhamentos(servico: ServicoLutadores) -> list[AcompanhamentoSaida]:
    return [_saida(a) for a in servico.acompanhamentos()]


@router.get(
    "/extracoes/{extracao_id}/quadros",
    summary="As pessoas e os lutadores nos quadros em volta de um instante (administrador)",
    responses=_erros(*_BLOQUEIOS),
)
def quadros(
    extracao_id: uuid.UUID,
    servico: ServicoLutadores,
    ms: Annotated[float, Query(ge=0, le=DURACAO_MAXIMA_MS, allow_inf_nan=False)] = 0,
) -> QuadrosSaida:
    lido = servico.quadros(extracao_id, ms)
    return QuadrosSaida(
        pedaco=lido.pedaco,
        proximo_ms=lido.proximo_ms,
        quadros=[
            QuadroSaida(
                ms=quadro.timestamp_ms,
                pessoas=[tuple(round(v, 4) for v in p.bbox) for p in quadro.persons],
                lutadores=(item[0], item[1]),
                duvida=(bool((item[2] or 0) & 1), bool((item[2] or 0) & 2)),
            )
            for quadro, item in zip(lido.quadros, lido.trilha, strict=True)
        ],
    )


@router.put(
    "/extracoes/{extracao_id}/lutadores",
    summary="Marca quem são os dois lutadores num quadro; refaz só o trecho até a marca seguinte (administrador)",
    responses=_erros(*_BLOQUEIOS) | documentar(422, "entrada-invalida", "marca-invalida"),
)
def marcar_lutadores(extracao_id: uuid.UUID, dados: MarcaEntrada, servico: ServicoLutadores) -> AcompanhamentoSaida:
    return _saida(servico.marcar(extracao_id, dados.pedaco, dados.posicao, dados.lutadores))


@router.post(
    "/extracoes/{extracao_id}/acompanhar",
    summary="Segue os lutadores por mais alguns minutos de vídeo; pare quando não vier `andando` (administrador)",
    responses=_erros(*_BLOQUEIOS, "sem-lutadores"),
)
def acompanhar(extracao_id: uuid.UUID, servico: ServicoLutadores) -> AcompanhamentoSaida:
    return _saida(servico.acompanhar(extracao_id))


@router.post(
    "/extracoes/{extracao_id}/sugestoes",
    summary="Procura golpes com as regras atuais, só nos dois lutadores (administrador)",
    responses=_erros(*_BLOQUEIOS, "sem-lutadores", "acompanhamento-aberto"),
)
def sugerir(extracao_id: uuid.UUID, servico: ServicoLutadores) -> list[SugestaoSaida]:
    return _sugestoes(servico.sugerir(extracao_id))


@router.get(
    "/extracoes/{extracao_id}/sugestoes",
    summary="Os golpes sugeridos que estão valendo (administrador)",
    responses=_erros_do_laboratorio(_AUSENTE, documentar(503, *_SEM_ARMAZENAMENTO)),
)
def sugestoes(extracao_id: uuid.UUID, servico: ServicoLutadores) -> list[SugestaoSaida]:
    return _sugestoes(servico.sugestoes(extracao_id))
