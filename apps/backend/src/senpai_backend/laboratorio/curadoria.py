"""Revisão dos golpes dos vídeos da pasta (F09 entrega 3: 3b-1, #322; 3b-4, #332; lances, #334, #336 e #338).

- **Lance** (LX2): as sugestões próximas, dos dois lutadores, viram uma pergunta só. As prováveis (LX3, `filtro.py`)
  formam os lances; as outras entram no lance vizinho ou ficam guardadas, e 1 em cada `AMOSTRA` lances guardados aparece
  sem aviso, para medir se o filtro perde golpes (LX4).
- **Fila** (LS2 e LS10): os lances a responder, só dos vídeos que a tela pede (os da pasta aberta), com licença válida,
  acompanhamento terminado e os lados ditos. A ordem é a dos IDs, que são sorteados: mistura os vídeos e não muda de uma
  visita para outra.
- **Resposta** (LO9 e LY2): a pessoa responde a cada sugestão do lance e diz os golpes que viu. Nenhuma vira "não teve
  golpe" sem ela dizer. Guarda quem revisou e o Dan do momento, e nunca muda: responder de novo cria outra, que
  substitui a antiga.
- **Fora do treino** (LY7): o "não teve golpe" a até `MESMO_GOLPE_MS` de um golpe confirmado do mesmo lutador, que pode
  ser o mesmo golpe. A resposta fica como a pessoa a deu.
- **A conferir** (LY8): os lances com golpe da primeira versão, que dizia "não teve golpe" pela pessoa, voltam à fila.
- **Dúvida** (LS4): os motivos só vêm com o lance respondido. A técnica sugerida não sai daqui (LW8): ela vem da altura
  da mão, que na guarda já parece golpe.
- **Já respondido** (LX7): não é perguntado de novo o que tem resposta ou um golpe confirmado a até `VISTO_MS`.
- **Refazer o acompanhamento** (LS9) cria sugestões novas, e a resposta é sobre o golpe no vídeo: vale para a sugestão
  nova do mesmo lutador, a até `PERTO_MS` da antiga. Sem correspondência, o golpe volta à fila, e a resposta fica.
- **Marca** (LW2 a LW5): é uma resposta de golpe, no instante que a pessoa escolheu. Perto de uma sugestão do mesmo
  lutador, responde a ela; senão, fica sem sugestão, e é um golpe que o sistema não viu. Apagar é descartar. Dois golpes
  do mesmo lutador podem ser quase juntos, como no Ni-Waza (LZ4): só não cabem no mesmo quadro.
- **Vídeo assistido** (LW6 e LW7): as sugestões sem resposta saem da fila, mas não viram resposta de ninguém.
- **Peso** (LB5 e LS11): abaixo do 2º Dan, a resposta é guardada, mas não treina.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import aliased

from senpai_backend.laboratorio import regras
from senpai_backend.laboratorio.erros import ErroLaboratorio
from senpai_backend.laboratorio.lutadores import Acompanhamento, Lado, ler_acompanhamento
from senpai_backend.laboratorio.servico import Laboratorio, consulta_dos_videos
from senpai_backend.models.dominio import Usuario
from senpai_backend.models.laboratorio import (
    LabAcompanhamento,
    LabAssistido,
    LabExtracao,
    LabResposta,
    LabSugestao,
    LabVideo,
)

Valor = Literal["ippon", "invalido", "nao-golpe", "descartar"]

# Lances por vez (LO5) e os últimos respondidos, que a tela mostra para corrigir.
LANCES_POR_VEZ = 100
ULTIMOS = 20
# Até esta distância, a sugestão nova é o mesmo golpe da antiga (LS9). As do mesmo lutador ficam bem mais longe entre si.
PERTO_MS = 300
# Dois instantes a até esta distância são o mesmo quadro do vídeo (LZ4): sobra só o arredondamento.
MESMO_QUADRO_MS = 5
# Sugestões a até esta distância uma da outra são o mesmo lance (LX2), que não passa de `MAIOR_LANCE_MS`.
JUNTOS_MS = 1500
MAIOR_LANCE_MS = 6000
# Dos lances pouco prováveis, 1 em cada tantos aparece (LX4).
AMOSTRA = 5
# No resumo (LW9), o sistema viu o golpe se sugeriu um do mesmo lutador até esta distância: ele aponta o pico da
# velocidade da mão, e a pessoa, o instante em que o golpe acerta.
VISTO_MS = 500
# O que a tela mostra antes e depois do lance: um golpe marcado ali aparece nele.
EM_VOLTA_MS = 2000
# Uma sugestão "sem golpe" a até esta distância de um golpe do mesmo lutador não treina (LY7).
MESMO_GOLPE_MS = 1000
# Quando a primeira versão dos lances (#334) recebeu respostas (LY8).
PRIMEIRA_VERSAO = (datetime(2027, 1, 1, 15, 30, tzinfo=UTC), datetime(2027, 1, 1, 15, 46, tzinfo=UTC))
GOLPES: tuple[Valor, ...] = ("ippon", "invalido")
# O que a pessoa diz de cada sugestão (LY2): `golpe`, que houve, e o golpe vem à parte.
Dita = Literal["golpe", "nao-golpe", "descartar"]


@dataclass(frozen=True)
class Resposta:
    """O que a pessoa disse: a técnica nula é "não deu para ver"."""

    valor: Valor
    lutador: Literal[1, 2] | None
    tecnica: str | None


@dataclass(frozen=True)
class Marca:
    """Um golpe que a pessoa disse que houve: na luta inteira ou ao revisar uma sugestão."""

    resposta: LabResposta
    lado: Lado | None


@dataclass(frozen=True)
class Resumo:
    """O que as sugestões acertaram; só depois de assistir ao vídeo inteiro (LW9)."""

    vistos: int
    perdidos: int
    falsos: int


@dataclass(frozen=True)
class Marcas:
    extracao_id: uuid.UUID
    golpes: list[Marca]
    assistido: bool
    resumo: Resumo | None


@dataclass(frozen=True)
class Lance:
    """As sugestões próximas de um vídeo, na ordem dele."""

    sugestoes: list[LabSugestao]
    provavel: bool

    @property
    def id(self) -> uuid.UUID:
        return self.sugestoes[0].id

    @property
    def extracao_id(self) -> uuid.UUID:
        return self.sugestoes[0].extracao_id

    @property
    def de_ms(self) -> float:
        return self.sugestoes[0].impacto_ms

    @property
    def ate_ms(self) -> float:
        return self.sugestoes[-1].impacto_ms


@dataclass(frozen=True)
class SugestaoLida:
    sugestao: LabSugestao
    # De que lado é quem teria dado o golpe.
    lado: Lado | None
    resposta: Dita | None
    # Nulo sem resposta.
    treina: bool | None


@dataclass(frozen=True)
class LanceLido:
    lance: Lance
    sugestoes: list[SugestaoLida]
    golpes: list[Marca]
    respondido: bool
    conferir: bool


@dataclass(frozen=True)
class Fila:
    lances: list[LanceLido]
    faltam: int
    respondidos: int
    guardados: int
    ultimos: list[LanceLido]
    peso: int | None


def conferir(sugestoes: Sequence[LabSugestao], golpes: Sequence[LabResposta]) -> Resumo:
    """Cada sugestão vale para um golpe só, e os pares mais próximos vêm primeiro."""
    pares = sorted(
        (abs(s.impacto_ms - g.impacto_ms), i, k)
        for i, s in enumerate(sugestoes)
        for k, g in enumerate(golpes)
        if s.lutador == g.lutador and abs(s.impacto_ms - g.impacto_ms) <= VISTO_MS
    )
    usadas: set[int] = set()
    vistos: set[int] = set()
    for _, i, k in pares:
        if i not in usadas and k not in vistos:
            usadas.add(i)
            vistos.add(k)
    return Resumo(len(vistos), len(golpes) - len(vistos), len(sugestoes) - len(usadas))


def casar(
    sugestoes: Sequence[LabSugestao], respostas: Sequence[LabResposta]
) -> dict[uuid.UUID, LabResposta]:
    """A resposta de cada sugestão de um vídeo; `respostas`, só as que valem, da mais nova para a mais antiga."""
    valendo = {s.id for s in sugestoes}
    dadas = {r.sugestao_id: r for r in reversed(respostas) if r.sugestao_id in valendo and r.sugestao_id is not None}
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
                if s.id not in dadas
                and s.lutador == getattr(resposta, coluna)
                and abs(s.impacto_ms - resposta.impacto_ms) <= PERTO_MS
            ]
            if perto:
                dadas[min(perto, key=lambda s: abs(s.impacto_ms - resposta.impacto_ms)).id] = resposta
                usadas.add(resposta.id)
    return dadas


def _em_sequencia(sugestoes: Iterable[LabSugestao]) -> list[list[LabSugestao]]:
    grupos: list[list[LabSugestao]] = []
    for s in sorted(sugestoes, key=lambda s: (s.impacto_ms, s.lutador)):
        if (
            grupos
            and s.impacto_ms - grupos[-1][-1].impacto_ms <= JUNTOS_MS
            and s.impacto_ms - grupos[-1][0].impacto_ms <= MAIOR_LANCE_MS
        ):
            grupos[-1].append(s)
        else:
            grupos.append([s])
    return grupos


def agrupar(sugestoes: Sequence[LabSugestao]) -> list[Lance]:
    """Os lances de um vídeo (LX2). A sugestão ainda não avaliada pelo filtro conta como provável."""
    provaveis = _em_sequencia(s for s in sugestoes if s.provavel is not False)
    centros = [[s.impacto_ms for s in grupo] for grupo in provaveis]
    sobras = []
    for s in sugestoes:
        if s.provavel is not False:
            continue
        distancia, k = min(
            ((min(abs(ms - s.impacto_ms) for ms in centro), k) for k, centro in enumerate(centros)),
            default=(JUNTOS_MS + 1, -1),
        )
        if distancia <= JUNTOS_MS:
            provaveis[k].append(s)
        else:
            sobras.append(s)
    return [
        Lance(sorted(grupo, key=lambda s: (s.impacto_ms, s.lutador)), provavel)
        for grupos, provavel in ((provaveis, True), (_em_sequencia(sobras), False))
        for grupo in grupos
    ]


def falta_responder(lance: Lance, dadas: Mapping[uuid.UUID, LabResposta], golpes: Iterable[LabResposta]) -> bool:
    """Ainda há uma sugestão, das prováveis se o lance é provável, sem resposta nem golpe confirmado perto (LX7)."""
    instantes = [g.impacto_ms for g in golpes]
    return any(
        s.id not in dadas and all(abs(s.impacto_ms - ms) > VISTO_MS for ms in instantes)
        for s in lance.sugestoes
        if not lance.provavel or s.provavel is not False
    )


def treina(sugestao: LabSugestao, dita: Dita, golpes: Iterable[LabResposta]) -> bool:
    """Se o que a pessoa disse da sugestão serve de exemplo (LY7); o golpe treina pela marca dele."""
    return dita == "nao-golpe" and all(
        g.lutador != sugestao.lutador or abs(g.impacto_ms - sugestao.impacto_ms) > MESMO_GOLPE_MS for g in golpes
    )


def da_primeira_versao(resposta: LabResposta) -> bool:
    return PRIMEIRA_VERSAO[0] <= resposta.criada_em < PRIMEIRA_VERSAO[1]


def na_amostra(lance: Lance) -> bool:
    """Se um lance pouco provável aparece (LX4). O ID é sorteado: a escolha não depende do vídeo e não muda."""
    return lance.id.int % AMOSTRA == 0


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

    def _assistidos(self, extracoes: Iterable[uuid.UUID]) -> set[uuid.UUID]:
        consulta = select(LabAssistido.extracao_id).where(LabAssistido.extracao_id.in_(list(extracoes)))
        return set(self._db.scalars(consulta))

    def _travar(self, extracao_id: uuid.UUID) -> LabExtracao:
        """O vídeo antes da extração, na mesma ordem da retirada; e a licença conferida de novo."""
        extracao = self._db.get_one(LabExtracao, extracao_id)
        self._db.get(LabVideo, extracao.video_id, with_for_update=True)
        self._db.refresh(extracao, with_for_update=True)
        if extracao_id not in self._liberadas([extracao_id]):
            raise ErroLaboratorio("extracao-bloqueada")
        return extracao

    def _gravar(
        self,
        extracao_id: uuid.UUID,
        sugestao: LabSugestao | None,
        dados: Resposta,
        substitui: uuid.UUID | None,
        impacto_ms: float,
    ) -> LabResposta:
        linha = LabResposta(
            extracao_id=extracao_id,
            sugestao_id=None if sugestao is None else sugestao.id,
            impacto_ms=impacto_ms,
            lutador_sugerido=None if sugestao is None else sugestao.lutador,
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
        if substitui is not None:
            self._auditar("resposta_corrigida", "lab_resposta", linha.id)
        elif sugestao is not None:
            self._auditar("golpe_respondido", "lab_resposta", linha.id)
        else:
            self._auditar("golpe_marcado", "lab_resposta", linha.id)
        return linha

    def _pronto(self, extracao_id: uuid.UUID) -> Acompanhamento:
        acompanhamento = self._acompanhamentos([extracao_id]).get(extracao_id)
        if acompanhamento is None or not pronto(acompanhamento):
            raise ErroLaboratorio("acompanhamento-aberto")
        return acompanhamento

    @staticmethod
    def _ler_lance(
        lance: Lance,
        acompanhamento: Acompanhamento,
        dadas: Mapping[uuid.UUID, LabResposta],
        golpes: Sequence[LabResposta],
    ) -> LanceLido:
        perto = [
            g
            for g in sorted(golpes, key=lambda g: g.impacto_ms)
            if lance.de_ms - EM_VOLTA_MS <= g.impacto_ms <= lance.ate_ms + EM_VOLTA_MS
        ]
        sugestoes = []
        for s in lance.sugestoes:
            dada = dadas.get(s.id)
            dita: Dita | None = None
            if dada is not None:
                dita = "golpe" if dada.resposta in GOLPES else dada.resposta  # type: ignore[assignment]
            sugestoes.append(
                SugestaoLida(
                    s,
                    acompanhamento.lado(s.impacto_ms, s.lutador),
                    dita,
                    None if dita is None else treina(s, dita, golpes),
                )
            )
        conferir = any(da_primeira_versao(g) for g in perto) and any(
            dadas[s.id].resposta not in GOLPES and da_primeira_versao(dadas[s.id])
            for s in lance.sugestoes
            if s.id in dadas
        )
        return LanceLido(
            lance=lance,
            sugestoes=sugestoes,
            golpes=[Marca(g, acompanhamento.lado(g.impacto_ms, g.lutador)) for g in perto if g.lutador is not None],
            respondido=not conferir and not falta_responder(lance, dadas, golpes),
            conferir=conferir,
        )

    # --- Casos de uso ----------------------------------------------------------------------------------------------

    def prontas(self, extracoes: Sequence[uuid.UUID]) -> list[uuid.UUID]:
        """As extrações que entram na revisão (LS10)."""
        self._exigir("lab_resposta")
        return [i for i, a in self._acompanhamentos(self._liberadas(extracoes)).items() if pronto(a)]

    def fila(self, extracoes: Sequence[uuid.UUID]) -> Fila:
        prontas = self.prontas(extracoes)
        acompanhamentos = self._acompanhamentos(prontas)
        respostas: defaultdict[uuid.UUID | None, list[LabResposta]] = defaultdict(list)
        for resposta in self._valendo(prontas):
            respostas[resposta.extracao_id].append(resposta)
        sugestoes: defaultdict[uuid.UUID, list[LabSugestao]] = defaultdict(list)
        for sugestao in self._sugestoes(prontas):
            sugestoes[sugestao.extracao_id].append(sugestao)
        assistidos = self._assistidos(prontas)

        faltam: list[LanceLido] = []
        feitos: list[tuple[datetime, LanceLido]] = []
        guardados = 0
        for video, lista in sugestoes.items():
            dadas = casar(lista, respostas[video])
            golpes = [r for r in respostas[video] if r.resposta in GOLPES]
            for lance in agrupar(lista):
                lido = self._ler_lance(lance, acompanhamentos[video], dadas, golpes)
                if lido.respondido:
                    em = [dadas[s.id].criada_em for s in lance.sugestoes if s.id in dadas]
                    feitos.append((max([*em, *(g.resposta.criada_em for g in lido.golpes)]), lido))
                elif video in assistidos:
                    continue
                elif lance.provavel or lido.conferir or na_amostra(lance):
                    faltam.append(lido)
                else:
                    guardados += 1
        faltam.sort(key=lambda lido: (not lido.conferir, lido.lance.id))
        feitos.sort(key=lambda feito: (feito[0], feito[1].lance.id), reverse=True)
        return Fila(
            lances=faltam[:LANCES_POR_VEZ],
            faltam=len(faltam),
            respondidos=len(feitos),
            guardados=guardados,
            ultimos=[lido for _, lido in feitos[:ULTIMOS]],
            peso=regras.peso_do_dan(self._db.get_one(Usuario, self._eu).graduacao),
        )

    def responder(
        self,
        extracao_id: uuid.UUID,
        ditas: Mapping[uuid.UUID, Dita],
        golpes: Sequence[tuple[float, Resposta]],
    ) -> LanceLido:
        """Guarda os golpes que a pessoa viu no lance e o que ela disse de cada sugestão dele (LY2 a LY6)."""
        extracao = self._aberta(extracao_id)
        pedidas = set(ditas)
        valendo = self._sugestoes([extracao_id])
        lance = Lance(
            sorted((s for s in valendo if s.id in pedidas), key=lambda s: (s.impacto_ms, s.lutador)), provavel=True
        )
        if len(lance.sugestoes) != len(pedidas):
            raise ErroLaboratorio("sugestao-substituida")
        for ms, dados in golpes:
            # A marca que a pessoa disse que não foi golpe não recebe o que ela pôs ao lado.
            self._golpear(extracao, ms, dados, {i for i, dita in ditas.items() if dita == "golpe"})
        dadas = casar(valendo, self._valendo([extracao_id]))
        for s in lance.sugestoes:
            dita, dada = ditas[s.id], dadas.get(s.id)
            if dada is not None and dada.resposta in GOLPES:
                if dita == "golpe" or dada.sugestao_id == s.id:
                    continue
                dada = None
            # No instante de um golpe, a outra sugestão não diz nada: é o mesmo golpe ou quem não golpeou.
            valor: Valor = "descartar" if dita == "golpe" else dita
            if dada is None or dada.resposta != valor or da_primeira_versao(dada):
                dados = Resposta(valor, None, None)
                self._gravar(extracao_id, s, dados, None if dada is None else dada.id, s.impacto_ms)
        respostas = self._valendo([extracao_id])
        vistos = [r for r in respostas if r.resposta in GOLPES]
        return self._ler_lance(lance, self._pronto(extracao_id), casar(valendo, respostas), vistos)

    def _sem_correcao(self, resposta_id: uuid.UUID) -> None:
        if self._db.scalar(select(LabResposta.id).where(LabResposta.substitui_id == resposta_id)) is not None:
            raise ErroLaboratorio("resposta-corrigida")

    # --- A luta inteira (3b-4) -------------------------------------------------------------------------------------

    def marcas(self, extracoes: Sequence[uuid.UUID]) -> list[Marcas]:
        """Os golpes que a pessoa confirmou em cada vídeo pronto, na ordem do vídeo."""
        self._exigir("lab_resposta")
        acompanhamentos = {
            i: a for i, a in self._acompanhamentos(self._liberadas(extracoes)).items() if pronto(a)
        }
        golpes: defaultdict[uuid.UUID | None, list[LabResposta]] = defaultdict(list)
        for resposta in self._valendo(acompanhamentos):
            if resposta.resposta in GOLPES:
                golpes[resposta.extracao_id].append(resposta)
        assistidos = self._assistidos(acompanhamentos)
        sugestoes: defaultdict[uuid.UUID, list[LabSugestao]] = defaultdict(list)
        for sugestao in self._sugestoes(assistidos):
            sugestoes[sugestao.extracao_id].append(sugestao)
        return [
            Marcas(
                extracao_id=i,
                golpes=[
                    Marca(g, acompanhamento.lado(g.impacto_ms, g.lutador))
                    for g in sorted(golpes[i], key=lambda g: (g.impacto_ms, g.lutador))
                    if g.lutador is not None
                ],
                assistido=i in assistidos,
                resumo=conferir(sugestoes[i], golpes[i]) if i in assistidos else None,
            )
            for i, acompanhamento in acompanhamentos.items()
        ]

    def _aberta(self, extracao_id: uuid.UUID) -> LabExtracao:
        self._exigir("lab_extracao", extracao_id)
        if self._db.get(LabExtracao, extracao_id) is None:
            raise ErroLaboratorio("nao-encontrado")
        extracao = self._travar(extracao_id)
        self._pronto(extracao_id)
        return extracao

    def _conferir_instante(
        self, extracao: LabExtracao, ms: float, lutador: int, outra_que: uuid.UUID | None = None
    ) -> None:
        if not (extracao.inicio_ms or 0) <= ms <= (extracao.fim_ms or 0):
            raise ErroLaboratorio("instante-invalido")
        for r in self._valendo([extracao.id]):
            if r.id != outra_que and r.lutador == lutador and abs(r.impacto_ms - ms) <= MESMO_QUADRO_MS:
                raise ErroLaboratorio("golpe-ja-marcado")

    def golpear(self, extracao_id: uuid.UUID, ms: float, dados: Resposta) -> Marcas:
        """Um golpe que a pessoa viu na luta (LW2)."""
        self._golpear(self._aberta(extracao_id), ms, dados)
        return self.marcas([extracao_id])[0]

    def _golpear(
        self, extracao: LabExtracao, ms: float, dados: Resposta, so: Collection[uuid.UUID] | None = None
    ) -> None:
        """Perto de uma sugestão do mesmo lutador, responde a ela (LW5); com `so`, apenas se for uma destas."""
        extracao_id = extracao.id
        assert dados.lutador is not None  # a rota só aceita golpe
        self._conferir_instante(extracao, ms, dados.lutador)
        perto = [
            s
            for s in self._sugestoes([extracao_id])
            if s.lutador == dados.lutador and abs(s.impacto_ms - ms) <= PERTO_MS and (so is None or s.id in so)
        ]
        sugestao = min(perto, key=lambda s: abs(s.impacto_ms - ms), default=None)
        substitui = None
        if sugestao is not None:
            dada = next((r for r in self._valendo([extracao_id]) if casar([sugestao], [r])), None)
            if dada is not None and dada.resposta in GOLPES:
                # A sugestão já foi respondida como golpe do outro lutador: este é mais um.
                sugestao = None
            elif dada is not None:
                # A pessoa tinha dito que ali não havia golpe; agora viu que há.
                substitui = dada.id
        self._gravar(extracao_id, sugestao, dados, substitui, ms)

    def _marca(self, resposta_id: uuid.UUID) -> tuple[LabResposta, LabExtracao]:
        self._exigir("lab_resposta", resposta_id)
        antiga = self._db.get(LabResposta, resposta_id)
        if antiga is None or antiga.extracao_id is None or antiga.resposta not in GOLPES:
            raise ErroLaboratorio("nao-encontrado")
        extracao = self._aberta(antiga.extracao_id)
        self._sem_correcao(resposta_id)
        return antiga, extracao

    def corrigir_marca(self, resposta_id: uuid.UUID, ms: float, dados: Resposta) -> Marcas:
        """Muda o instante, quem golpeou, o valor ou a técnica (LW4)."""
        antiga, extracao = self._marca(resposta_id)
        assert dados.lutador is not None  # a rota só aceita golpe
        self._conferir_instante(extracao, ms, dados.lutador, resposta_id)
        sugestao = None if antiga.sugestao_id is None else self._db.get(LabSugestao, antiga.sugestao_id)
        # Levada para longe, a marca deixa de ser sobre a sugestão, que volta a esperar resposta.
        if sugestao is not None and abs(sugestao.impacto_ms - ms) > PERTO_MS:
            sugestao = None
        self._gravar(extracao.id, sugestao, dados, resposta_id, ms)
        return self.marcas([extracao.id])[0]

    def apagar_marca(self, resposta_id: uuid.UUID) -> Marcas:
        """A marca foi um engano: fica no histórico como descartada, que não treina."""
        antiga, extracao = self._marca(resposta_id)
        sugestao = None if antiga.sugestao_id is None else self._db.get(LabSugestao, antiga.sugestao_id)
        self._gravar(extracao.id, sugestao, Resposta("descartar", None, None), resposta_id, antiga.impacto_ms)
        return self.marcas([extracao.id])[0]

    def assistir(self, extracao_id: uuid.UUID) -> Marcas:
        """A pessoa viu o vídeo inteiro e marcou todos os golpes que viu (LW6). Repetir não muda nada."""
        self._aberta(extracao_id)
        if extracao_id not in self._assistidos([extracao_id]):
            linha = LabAssistido(
                extracao_id=extracao_id,
                revisor_id=self._eu,
                graduacao=self._db.get_one(Usuario, self._eu).graduacao,
                criada_em=self._agora(),
            )
            self._db.add(linha)
            self._db.flush()
            self._auditar("video_assistido", "lab_extracao", extracao_id)
        return self.marcas([extracao_id])[0]
