"""Fila de Curadoria com os vídeos da pasta (F09 entrega 3, 3b-1, #322; decisões LO5 a LO9 e LS2 a LS12).

- **Fila** (LS2 e LS10): os golpes sugeridos sem resposta, só dos vídeos que a tela pede (os da pasta aberta), com
  licença válida, acompanhamento terminado e os lados ditos. A ordem é a dos IDs, que são sorteados: mistura os vídeos e
  as sugestões com e sem dúvida, e não muda de uma visita para outra. Golpes quase juntos dos dois ficam em seguida.
- **Palpite** (LU2 e LU6, #324): a fila leva a técnica sugerida, para a tela mostrar o que foi detectado. Os motivos de
  dúvida só vêm com a resposta salva (LS4).
- **Resposta** (LO9): guarda quem revisou e o Dan do momento, e nunca muda. Corrigir cria outra, que substitui a antiga.
- **Refazer o acompanhamento** (LS9) cria sugestões novas, e a resposta é sobre o golpe no vídeo: vale para a sugestão
  nova do mesmo lutador, a até `PERTO_MS` da antiga. Sem correspondência, o golpe volta à fila, e a resposta fica.
- **Peso** (LB5 e LS11): abaixo do 2º Dan, a resposta é guardada, mas não treina.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import aliased

from senpai_backend.laboratorio import regras
from senpai_backend.laboratorio.erros import ErroLaboratorio
from senpai_backend.laboratorio.lutadores import Acompanhamento, Lado, ler_acompanhamento
from senpai_backend.laboratorio.servico import Laboratorio, consulta_dos_videos
from senpai_backend.models.dominio import Usuario
from senpai_backend.models.laboratorio import LabAcompanhamento, LabExtracao, LabResposta, LabSugestao, LabVideo

# Golpes por vez (LO5) e respostas recentes que a tela mostra para corrigir.
GOLPES_POR_VEZ = 100
ULTIMAS = 20
# Até esta distância, a sugestão nova é o mesmo golpe da antiga (LS9). As do mesmo lutador ficam bem mais longe entre si.
PERTO_MS = 300
# Os golpes marcados como quase juntos ficam a cerca de meio segundo um do outro.
JUNTOS_MS = 1000

Valor = Literal["ippon", "invalido", "nao-golpe", "descartar"]


@dataclass(frozen=True)
class Resposta:
    """O que a pessoa disse: a técnica nula é "não deu para ver"."""

    valor: Valor
    lutador: Literal[1, 2] | None
    tecnica: str | None


@dataclass(frozen=True)
class Golpe:
    sugestao: LabSugestao
    lado: Lado | None


@dataclass(frozen=True)
class Respondida:
    resposta: LabResposta
    golpe: Golpe
    lado: Lado | None
    treina: bool


@dataclass(frozen=True)
class Fila:
    golpes: list[Golpe]
    faltam: int
    respondidos: int
    ultimas: list[Respondida]
    graduacao: str | None
    peso: int | None


def casar(sugestoes: Sequence[LabSugestao], respostas: Sequence[LabResposta]) -> set[uuid.UUID]:
    """As sugestões de um vídeo que já têm resposta; `respostas`, só as que valem, da mais nova para a mais antiga."""
    valendo = {s.id for s in sugestoes}
    respondidas = {r.sugestao_id for r in respostas if r.sugestao_id in valendo}
    antigas = [r for r in respostas if r.sugestao_id not in valendo]
    # Primeiro, o lutador da sugestão antiga; depois, quem a pessoa disse que golpeou, se os lados foram corrigidos.
    usadas: set[uuid.UUID] = set()
    for coluna in ("lutador_sugerido", "lutador"):
        for resposta in antigas:
            if resposta.id in usadas:
                continue
            perto = [
                s
                for s in sugestoes
                if s.id not in respondidas
                and s.lutador == getattr(resposta, coluna)
                and abs(s.impacto_ms - resposta.impacto_ms) <= PERTO_MS
            ]
            if perto:
                respondidas.add(min(perto, key=lambda s: abs(s.impacto_ms - resposta.impacto_ms)).id)
                usadas.add(resposta.id)
    return {i for i in respondidas if i is not None}


def sortear(sugestoes: Iterable[LabSugestao]) -> list[LabSugestao]:
    """Na ordem dos IDs, com o par de golpes quase juntos em seguida (LS2)."""
    grupos: list[list[LabSugestao]] = []
    for s in sorted(sugestoes, key=lambda s: (s.extracao_id, s.impacto_ms, s.lutador)):
        anterior = grupos[-1] if grupos else []
        if (
            len(anterior) == 1
            and anterior[0].extracao_id == s.extracao_id
            and anterior[0].lutador != s.lutador
            and s.impacto_ms - anterior[0].impacto_ms <= JUNTOS_MS
            and all("golpes-simultaneos" in x.motivos for x in (anterior[0], s))
        ):
            anterior.append(s)
        else:
            grupos.append([s])
    return [s for grupo in sorted(grupos, key=lambda grupo: grupo[0].id) for s in grupo]


def pronto(acompanhamento: Acompanhamento) -> bool:
    """Terminado, com os golpes sugeridos e os lados ditos em cada marca (LS10)."""
    return (
        acompanhamento.situacao == "concluido"
        and acompanhamento.sugestoes_em is not None
        and all(t.lados is not None or t.lutadores == (None, None) for t in acompanhamento.trechos)
    )


class Curadoria(Laboratorio):
    # --- Auxiliares ------------------------------------------------------------------------------------------------

    def _acompanhamentos(self, extracoes: Iterable[uuid.UUID]) -> dict[uuid.UUID, Acompanhamento]:
        consulta = select(LabAcompanhamento).where(LabAcompanhamento.extracao_id.in_(list(extracoes)))
        return {linha.extracao_id: ler_acompanhamento(linha) for linha in self._db.scalars(consulta)}

    def _liberadas(self, extracoes: Iterable[uuid.UUID]) -> set[uuid.UUID]:
        """As extrações com poses e com licença válida hoje."""
        consulta = (
            consulta_dos_videos()
            .add_columns(LabExtracao.id)
            .join(LabExtracao, LabExtracao.video_id == LabVideo.id)
            .where(LabExtracao.id.in_(list(extracoes)), LabExtracao.situacao == "concluida")
        )
        hoje = regras.dia(self._agora())
        return {
            extracao_id
            for video, licenca, _, no_legado, extracao_id in self._db.execute(consulta)
            if regras.pode_extrair(regras.motivos(video, licenca, no_legado, hoje))
        }

    def _valendo(self, extracoes: Iterable[uuid.UUID]) -> list[LabResposta]:
        """As respostas que ninguém corrigiu, da mais nova para a mais antiga."""
        outra = aliased(LabResposta)
        consulta = (
            select(LabResposta)
            .where(
                LabResposta.extracao_id.in_(list(extracoes)),
                ~select(outra.id).where(outra.substitui_id == LabResposta.id).exists(),
            )
            .order_by(LabResposta.criada_em.desc(), LabResposta.id)
        )
        return list(self._db.scalars(consulta))

    def _sugestoes(self, extracoes: Iterable[uuid.UUID]) -> list[LabSugestao]:
        consulta = select(LabSugestao).where(
            LabSugestao.extracao_id.in_(list(extracoes)), LabSugestao.substituida_em.is_(None)
        )
        return list(self._db.scalars(consulta))

    def _travar(self, extracao_id: uuid.UUID) -> None:
        """O vídeo antes da extração, na mesma ordem da retirada; e a licença conferida de novo."""
        extracao = self._db.get_one(LabExtracao, extracao_id)
        self._db.get(LabVideo, extracao.video_id, with_for_update=True)
        self._db.refresh(extracao, with_for_update=True)
        if extracao_id not in self._liberadas([extracao_id]):
            raise ErroLaboratorio("extracao-bloqueada")

    def _gravar(
        self, sugestao: LabSugestao, dados: Resposta, substitui: uuid.UUID | None, impacto_ms: float
    ) -> Respondida:
        linha = LabResposta(
            extracao_id=sugestao.extracao_id,
            sugestao_id=sugestao.id,
            impacto_ms=impacto_ms,
            lutador_sugerido=sugestao.lutador,
            resposta=dados.valor,
            lutador=dados.lutador,
            tecnica=dados.tecnica,
            substitui_id=substitui,
            revisor_id=self._eu,
            graduacao=self._db.get_one(Usuario, self._eu).graduacao,
            criada_em=self._agora(),
        )
        self._db.add(linha)
        self._db.flush()
        if substitui is None:
            self._auditar("golpe_respondido", "lab_resposta", linha.id)
        else:
            self._auditar("resposta_corrigida", "lab_resposta", linha.id)
        return self._respondida(linha, sugestao, self._acompanhamentos([sugestao.extracao_id])[sugestao.extracao_id])

    @staticmethod
    def _respondida(linha: LabResposta, sugestao: LabSugestao, acompanhamento: Acompanhamento) -> Respondida:
        ms = sugestao.impacto_ms
        return Respondida(
            resposta=linha,
            golpe=Golpe(sugestao, acompanhamento.lado(ms, sugestao.lutador)),
            lado=None if linha.lutador is None else acompanhamento.lado(ms, linha.lutador),
            treina=linha.resposta != "descartar" and regras.peso_do_dan(linha.graduacao) is not None,
        )

    # --- Casos de uso ----------------------------------------------------------------------------------------------

    def fila(self, extracoes: Sequence[uuid.UUID]) -> Fila:
        self._exigir("lab_resposta")
        liberadas = self._liberadas(extracoes)
        acompanhamentos = self._acompanhamentos(liberadas)
        prontas = {i for i, a in acompanhamentos.items() if pronto(a)}
        respostas = self._valendo(liberadas)
        por_video: defaultdict[uuid.UUID | None, list[LabResposta]] = defaultdict(list)
        for resposta in respostas:
            por_video[resposta.extracao_id].append(resposta)
        sugestoes: defaultdict[uuid.UUID, list[LabSugestao]] = defaultdict(list)
        for sugestao in self._sugestoes(prontas):
            sugestoes[sugestao.extracao_id].append(sugestao)
        respondidas = {i for video, lista in sugestoes.items() for i in casar(lista, por_video[video])}
        faltam = sortear(s for lista in sugestoes.values() for s in lista if s.id not in respondidas)

        ultimas = [r for r in respostas if r.sugestao_id is not None][:ULTIMAS]
        delas = {
            s.id: s
            for s in self._db.scalars(select(LabSugestao).where(LabSugestao.id.in_([r.sugestao_id for r in ultimas])))
        }
        graduacao = self._db.get_one(Usuario, self._eu).graduacao
        return Fila(
            golpes=[
                Golpe(s, acompanhamentos[s.extracao_id].lado(s.impacto_ms, s.lutador)) for s in faltam[:GOLPES_POR_VEZ]
            ],
            faltam=len(faltam),
            respondidos=len(respondidas),
            ultimas=[
                self._respondida(r, s, acompanhamentos[s.extracao_id])
                for r in ultimas
                if (s := delas.get(r.sugestao_id)) is not None  # type: ignore[arg-type]
            ],
            graduacao=graduacao,
            peso=regras.peso_do_dan(graduacao),
        )

    def responder(self, sugestao_id: uuid.UUID, dados: Resposta) -> Respondida:
        self._exigir("lab_sugestao", sugestao_id)
        sugestao = self._db.get(LabSugestao, sugestao_id)
        if sugestao is None:
            raise ErroLaboratorio("nao-encontrado")
        extracao_id = sugestao.extracao_id
        self._travar(extracao_id)
        self._db.refresh(sugestao)
        if sugestao.substituida_em is not None:
            raise ErroLaboratorio("sugestao-substituida")
        if not pronto(self._acompanhamentos([extracao_id])[extracao_id]):
            raise ErroLaboratorio("acompanhamento-aberto")
        if sugestao_id in casar(self._sugestoes([extracao_id]), self._valendo([extracao_id])):
            raise ErroLaboratorio("golpe-respondido")
        return self._gravar(sugestao, dados, None, sugestao.impacto_ms)

    def corrigir(self, resposta_id: uuid.UUID, dados: Resposta) -> Respondida:
        """Outra resposta no lugar desta, que fica no histórico (LO9)."""
        self._exigir("lab_resposta", resposta_id)
        antiga = self._db.get(LabResposta, resposta_id)
        if antiga is None or antiga.extracao_id is None or antiga.sugestao_id is None:
            raise ErroLaboratorio("nao-encontrado")
        self._travar(antiga.extracao_id)
        if self._db.scalar(select(LabResposta.id).where(LabResposta.substitui_id == resposta_id)) is not None:
            raise ErroLaboratorio("resposta-corrigida")
        sugestao = self._db.get_one(LabSugestao, antiga.sugestao_id)
        return self._gravar(sugestao, dados, resposta_id, antiga.impacto_ms)
