"""Fila de Curadoria do laboratório de IA (F09 entrega 3, 3b-1, #322; LO5 a LO10 e LS2 a LS12) e golpes
marcados na luta inteira (3b-4, #332; LW1 a LW9).

Só o administrador da plataforma. O vídeo toca na tela, direto da pasta: a API não o recebe nem o manda.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal, Self

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, model_validator

from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import ServicoCuradoria, conferir_origem
from senpai_backend.api.erros import documentar
from senpai_backend.api.rotas.laboratorio import _AUSENTE, DURACAO_MAXIMA_MS, _erros
from senpai_backend.api.rotas.lutadores import MotivoDuvida, Tecnica
from senpai_backend.laboratorio.curadoria import Golpe, Marcas, Respondida, Resposta, Valor

router = APIRouter(prefix=f"{PREFIXO}/admin/laboratorio", tags=["laboratorio"], dependencies=[Depends(conferir_origem)])

VIDEOS_POR_FILA = 2000
Lutador = Literal[1, 2]
LadoSaida = Literal["aka", "shiro"]


class FilaEntrada(BaseModel):
    extracoes: list[uuid.UUID] = Field(max_length=VIDEOS_POR_FILA, description="As extrações dos vídeos da pasta aberta")


class RespostaDados(BaseModel):
    resposta: Valor = Field(
        description="`ippon` e `invalido`: houve golpe; `nao-golpe`: não houve; `descartar`: não dá para saber, não treina"
    )
    lutador: Lutador | None = Field(description="Quem golpeou; nulo, e só então, quando não houve golpe")
    tecnica: Tecnica | None = Field(description="Nulo quando não deu para ver, ou quando não houve golpe")

    @model_validator(mode="after")
    def _so_em_golpe(self) -> Self:
        if (self.resposta in ("ippon", "invalido")) != (self.lutador is not None):
            raise ValueError("diga quem golpeou quando houve golpe, e só então")
        if self.tecnica is not None and self.lutador is None:
            raise ValueError("a técnica só vale quando houve golpe")
        return self

    def dados(self) -> Resposta:
        return Resposta(self.resposta, self.lutador, self.tecnica)


class NovaResposta(RespostaDados):
    sugestao_id: uuid.UUID


Instante = Annotated[float, Field(ge=0, le=DURACAO_MAXIMA_MS, allow_inf_nan=False, description="O impacto, no vídeo")]


class MarcaDados(BaseModel):
    ms: Instante
    resposta: Literal["ippon", "invalido"]
    lutador: Lutador = Field(description="Quem golpeou")
    tecnica: Tecnica | None = Field(description="Nulo quando não deu para ver")

    def dados(self) -> Resposta:
        return Resposta(self.resposta, self.lutador, self.tecnica)


class MarcaSaida(BaseModel):
    id: uuid.UUID
    ms: float
    resposta: Literal["ippon", "invalido"]
    lutador: Lutador
    lado: LadoSaida | None = Field(description="O lado de quem golpeou; nulo quando a fita não foi vista")
    tecnica: Tecnica | None


class ResumoSaida(BaseModel):
    vistos: int = Field(description="Golpes marcados que o sistema também sugeriu, a até meio segundo")
    perdidos: int = Field(description="Golpes marcados que o sistema não sugeriu")
    falsos: int = Field(description="Sugestões sem golpe marcado")


class MarcasSaida(BaseModel):
    extracao_id: uuid.UUID
    golpes: list[MarcaSaida] = Field(description="Na ordem do vídeo, com os confirmados na revisão das sugestões")
    assistido: bool = Field(description="Alguém já viu o vídeo inteiro")
    resumo: ResumoSaida | None = Field(description="Nulo até alguém assistir ao vídeo inteiro")


class GolpeSaida(BaseModel):
    sugestao_id: uuid.UUID
    extracao_id: uuid.UUID
    lutador: Lutador = Field(description="Quem teria golpeado")
    lado: LadoSaida | None = Field(description="O lado dele; nulo quando a fita não foi vista")
    inicio_ms: float
    impacto_ms: float
    fim_ms: float


class RespostaSaida(BaseModel):
    id: uuid.UUID
    golpe: GolpeSaida
    resposta: Valor
    lutador: Lutador | None
    lado: LadoSaida | None = Field(description="O lado de quem golpeou")
    tecnica: Tecnica | None
    treina: bool = Field(description="Falso se foi descartado ou se quem respondeu está abaixo do 2º Dan")
    criada_em: datetime
    motivos: list[MotivoDuvida] = Field(description="Por que havia dúvida; só vem depois da resposta (LS4)")


class FilaSaida(BaseModel):
    golpes: list[GolpeSaida] = Field(description="Os próximos, no máximo 100, em ordem sorteada")
    faltam: int = Field(description="Quantos golpes destes vídeos estão sem resposta, com os desta lista")
    respondidos: int
    ultimas: list[RespostaSaida] = Field(description="As últimas respostas, para corrigir")
    peso: int | None = Field(description="O peso de quem responde, que é o número do Dan; nulo se não treina")


def _golpe(g: Golpe) -> GolpeSaida:
    s = g.sugestao
    return GolpeSaida(
        sugestao_id=s.id,
        extracao_id=s.extracao_id,
        lutador=s.lutador,  # type: ignore[arg-type]
        lado=g.lado,
        inicio_ms=s.inicio_ms,
        impacto_ms=s.impacto_ms,
        fim_ms=s.fim_ms,
    )


def _marcas(m: Marcas) -> MarcasSaida:
    return MarcasSaida(
        extracao_id=m.extracao_id,
        golpes=[
            MarcaSaida(
                id=g.resposta.id,
                ms=g.resposta.impacto_ms,
                resposta=g.resposta.resposta,  # type: ignore[arg-type]
                lutador=g.resposta.lutador,  # type: ignore[arg-type]
                lado=g.lado,
                tecnica=g.resposta.tecnica,  # type: ignore[arg-type]
            )
            for g in m.golpes
        ],
        assistido=m.assistido,
        resumo=None
        if m.resumo is None
        else ResumoSaida(vistos=m.resumo.vistos, perdidos=m.resumo.perdidos, falsos=m.resumo.falsos),
    )


def _resposta(r: Respondida) -> RespostaSaida:
    linha = r.resposta
    return RespostaSaida(
        id=linha.id,
        golpe=_golpe(r.golpe),
        resposta=linha.resposta,  # type: ignore[arg-type]
        lutador=linha.lutador,  # type: ignore[arg-type]
        lado=r.lado,
        tecnica=linha.tecnica,  # type: ignore[arg-type]
        treina=r.treina,
        criada_em=linha.criada_em,
        motivos=r.golpe.sugestao.motivos,  # type: ignore[arg-type]
    )


@router.post(
    "/curadoria/fila",
    summary="Os próximos golpes a revisar nos vídeos pedidos; não grava nada (administrador)",
    responses=_erros(),
)
def fila(dados: FilaEntrada, servico: ServicoCuradoria) -> FilaSaida:
    lida = servico.fila(dados.extracoes)
    return FilaSaida(
        golpes=[_golpe(g) for g in lida.golpes],
        faltam=lida.faltam,
        respondidos=lida.respondidos,
        ultimas=[_resposta(r) for r in lida.ultimas],
        peso=lida.peso,
    )


@router.post(
    "/curadoria/respostas",
    status_code=201,
    summary="Responde o que foi um golpe sugerido (administrador)",
    responses=_erros(
        _AUSENTE,
        documentar(409, "extracao-bloqueada", "acompanhamento-aberto", "sugestao-substituida", "golpe-respondido"),
    ),
)
def responder(dados: NovaResposta, servico: ServicoCuradoria) -> RespostaSaida:
    return _resposta(servico.responder(dados.sugestao_id, dados.dados()))


@router.post(
    "/curadoria/respostas/{resposta_id}/corrigir",
    status_code=201,
    summary="Cria outra resposta no lugar desta, que fica no histórico (administrador)",
    responses=_erros(_AUSENTE, documentar(409, "extracao-bloqueada", "resposta-corrigida")),
)
def corrigir(resposta_id: uuid.UUID, dados: RespostaDados, servico: ServicoCuradoria) -> RespostaSaida:
    return _resposta(servico.corrigir(resposta_id, dados.dados()))


@router.post(
    "/curadoria/marcas",
    summary="Os golpes já marcados nos vídeos pedidos; não grava nada (administrador)",
    responses=_erros(),
)
def marcas(dados: FilaEntrada, servico: ServicoCuradoria) -> list[MarcasSaida]:
    return [_marcas(m) for m in servico.marcas(dados.extracoes)]


_BLOQUEIOS = ("extracao-bloqueada", "acompanhamento-aberto")


@router.post(
    "/extracoes/{extracao_id}/marcas",
    status_code=201,
    summary="Marca um golpe visto na luta; perto de uma sugestão do mesmo lutador, responde a ela (administrador)",
    responses=_erros(
        _AUSENTE, documentar(409, *_BLOQUEIOS, "golpe-ja-marcado"), documentar(422, "instante-invalido")
    ),
)
def golpear(extracao_id: uuid.UUID, dados: MarcaDados, servico: ServicoCuradoria) -> MarcasSaida:
    return _marcas(servico.golpear(extracao_id, dados.ms, dados.dados()))


_DA_MARCA = _erros(
    _AUSENTE,
    documentar(409, *_BLOQUEIOS, "golpe-ja-marcado", "resposta-corrigida"),
    documentar(422, "instante-invalido"),
)


@router.post(
    "/curadoria/marcas/{resposta_id}/corrigir",
    status_code=201,
    summary="Cria outra marca no lugar desta, que fica no histórico (administrador)",
    responses=_DA_MARCA,
)
def corrigir_marca(resposta_id: uuid.UUID, dados: MarcaDados, servico: ServicoCuradoria) -> MarcasSaida:
    return _marcas(servico.corrigir_marca(resposta_id, dados.ms, dados.dados()))


@router.post(
    "/curadoria/marcas/{resposta_id}/apagar",
    status_code=201,
    summary="Descarta a marca, que fica no histórico e não treina (administrador)",
    responses=_erros(_AUSENTE, documentar(409, *_BLOQUEIOS, "resposta-corrigida")),
)
def apagar_marca(resposta_id: uuid.UUID, servico: ServicoCuradoria) -> MarcasSaida:
    return _marcas(servico.apagar_marca(resposta_id))


@router.post(
    "/extracoes/{extracao_id}/assistido",
    status_code=201,
    summary="Diz que o vídeo foi visto até o fim: as sugestões sem resposta saem da fila (administrador)",
    responses=_erros(_AUSENTE, documentar(409, *_BLOQUEIOS)),
)
def assistir(extracao_id: uuid.UUID, servico: ServicoCuradoria) -> MarcasSaida:
    return _marcas(servico.assistir(extracao_id))
