"""Revisão dos golpes do laboratório de IA (F09 entrega 3): por lances (#334 e #336; LX1 a LX7, LY1 a LY8) e na luta inteira (3b-4, #332;
LW1 a LW9).

Só o administrador da plataforma. O vídeo toca na tela, direto da pasta: a API não o recebe nem o manda.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import ServicoCuradoria, ServicoLutadores, conferir_origem
from senpai_backend.api.erros import documentar
from senpai_backend.api.rotas.laboratorio import _AUSENTE, DURACAO_MAXIMA_MS, _erros
from senpai_backend.api.rotas.lutadores import MotivoDuvida, Tecnica
from senpai_backend.laboratorio.curadoria import Dita, LanceLido, Marca, Marcas, Resposta

router = APIRouter(prefix=f"{PREFIXO}/admin/laboratorio", tags=["laboratorio"], dependencies=[Depends(conferir_origem)])

VIDEOS_POR_FILA = 2000
SUGESTOES_POR_LANCE = 200
GOLPES_POR_LANCE = 20
_BLOQUEIOS = ("extracao-bloqueada", "acompanhamento-aberto")
Lutador = Literal[1, 2]
LadoSaida = Literal["aka", "shiro"]


class FilaEntrada(BaseModel):
    extracoes: list[uuid.UUID] = Field(max_length=VIDEOS_POR_FILA, description="As extrações dos vídeos da pasta aberta")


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


class SugestaoDoLance(BaseModel):
    sugestao_id: uuid.UUID
    impacto_ms: float
    lutador: Lutador = Field(description="Quem teria golpeado")
    lado: LadoSaida | None = Field(description="O lado dele; nulo quando a fita não foi vista")
    resposta: Dita | None = Field(description="O que já foi dito dela; nulo sem resposta")
    treina: bool | None = Field(
        description="Se o `nao-golpe` serve de exemplo: falso perto de um golpe do mesmo lutador (LY7); nulo sem resposta"
    )


class SugestaoDados(BaseModel):
    sugestao_id: uuid.UUID
    resposta: Dita = Field(
        description="`golpe`, houve, e ele vem em `golpes` ou já está guardado; `nao-golpe`, não houve; `descartar`, não "
        "dá para saber, e não treina"
    )


class LanceDados(BaseModel):
    extracao_id: uuid.UUID
    sugestoes: list[SugestaoDados] = Field(
        min_length=1, max_length=SUGESTOES_POR_LANCE, description="Todas as do lance, cada uma com a sua resposta"
    )
    golpes: list[MarcaDados] = Field(max_length=GOLPES_POR_LANCE, description="Os golpes que ainda não foram guardados")


class LanceSaida(BaseModel):
    id: uuid.UUID
    extracao_id: uuid.UUID
    sugestoes: list[SugestaoDoLance] = Field(description="Na ordem do vídeo")
    golpes: list[MarcaSaida] = Field(description="Os já confirmados do começo ao fim do trecho, 2 s em volta")
    respondido: bool
    conferir: bool = Field(description="Respondido na primeira versão, volta para a pessoa conferir (LY8)")
    motivos: list[MotivoDuvida] = Field(description="Por que havia dúvida; só vem depois da resposta (LS4)")


class FilaSaida(BaseModel):
    lances: list[LanceSaida] = Field(description="Os próximos, no máximo 100, em ordem sorteada")
    faltam: int = Field(description="Quantos lances destes vídeos estão sem resposta, com os desta lista")
    respondidos: int
    guardados: int = Field(description="Lances pouco prováveis que não são perguntados")
    ultimos: list[LanceSaida] = Field(description="Os últimos respondidos, para corrigir")
    peso: int | None = Field(description="O peso de quem responde, que é o número do Dan; nulo se não treina")


def _marca(m: Marca) -> MarcaSaida:
    return MarcaSaida(
        id=m.resposta.id,
        ms=m.resposta.impacto_ms,
        resposta=m.resposta.resposta,  # type: ignore[arg-type]
        lutador=m.resposta.lutador,  # type: ignore[arg-type]
        lado=m.lado,
        tecnica=m.resposta.tecnica,  # type: ignore[arg-type]
    )


def _lance(lido: LanceLido) -> LanceSaida:
    return LanceSaida(
        id=lido.lance.id,
        extracao_id=lido.lance.extracao_id,
        sugestoes=[
            SugestaoDoLance(
                sugestao_id=s.sugestao.id,
                impacto_ms=s.sugestao.impacto_ms,
                lutador=s.sugestao.lutador,  # type: ignore[arg-type]
                lado=s.lado,
                resposta=s.resposta,
                treina=s.treina,
            )
            for s in lido.sugestoes
        ],
        golpes=[_marca(g) for g in lido.golpes],
        respondido=lido.respondido,
        conferir=lido.conferir,
        motivos=sorted({m for s in lido.lance.sugestoes for m in s.motivos}) if lido.respondido else [],  # type: ignore[misc]
    )


def _marcas(m: Marcas) -> MarcasSaida:
    return MarcasSaida(
        extracao_id=m.extracao_id,
        golpes=[_marca(g) for g in m.golpes],
        assistido=m.assistido,
        resumo=None
        if m.resumo is None
        else ResumoSaida(vistos=m.resumo.vistos, perdidos=m.resumo.perdidos, falsos=m.resumo.falsos),
    )


@router.post(
    "/curadoria/fila",
    summary="Os próximos lances a revisar nos vídeos pedidos; só avalia as sugestões novas (administrador)",
    responses=_erros(),
)
def fila(dados: FilaEntrada, servico: ServicoCuradoria, lutadores: ServicoLutadores) -> FilaSaida:
    lutadores.avaliar(servico.prontas(dados.extracoes))
    lida = servico.fila(dados.extracoes)
    return FilaSaida(
        lances=[_lance(x) for x in lida.lances],
        faltam=lida.faltam,
        respondidos=lida.respondidos,
        guardados=lida.guardados,
        ultimos=[_lance(x) for x in lida.ultimos],
        peso=lida.peso,
    )


@router.post(
    "/curadoria/lances",
    status_code=201,
    summary="Responde um lance: o que foi cada sugestão e os golpes que houve (administrador)",
    responses=_erros(
        _AUSENTE,
        documentar(409, *_BLOQUEIOS, "sugestao-substituida", "golpe-ja-marcado"),
        documentar(422, "instante-invalido"),
    ),
)
def responder(dados: LanceDados, servico: ServicoCuradoria) -> LanceSaida:
    golpes = [(g.ms, g.dados()) for g in dados.golpes]
    ditas = {s.sugestao_id: s.resposta for s in dados.sugestoes}
    return _lance(servico.responder(dados.extracao_id, ditas, golpes))


@router.post(
    "/curadoria/marcas",
    summary="Os golpes já marcados nos vídeos pedidos; não grava nada (administrador)",
    responses=_erros(),
)
def marcas(dados: FilaEntrada, servico: ServicoCuradoria) -> list[MarcasSaida]:
    return [_marcas(m) for m in servico.marcas(dados.extracoes)]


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
