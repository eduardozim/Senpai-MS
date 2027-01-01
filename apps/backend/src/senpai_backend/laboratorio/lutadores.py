"""Lutadores marcados e golpes sugeridos (F09 entrega 3, #310 e #312; decisões LO1 a LO4, LO7 e LP1 a LP5).

- **Marca** (LO1): a pessoa aponta os dois lutadores num quadro do vídeo; um deles, ou os dois, pode não aparecer. Cada
  marca abre um **trecho**, que vai até a marca seguinte ou o fim do vídeo. Marcar no meio refaz só o trecho novo: as
  marcas de depois continuam valendo.
- **Acompanhamento:** `senpai_ai_engine.tracking.MarkedTracker` segue os marcados, um número limitado de quadros por
  chamada; a tela chama de novo até acabar. Quando um lutador se perde, o trecho para ali, e a pessoa marca de novo.
  Nada é adivinhado: o que não foi visto fica vazio na trilha.
- **Encoberto** (LP1 e LP2): a pessoa diz que o lutador está em cena, mas atrás de alguém. O outro continua a ser
  seguido e, quando alguém aparece perto dele, o trecho para com uma **pergunta**. A resposta é uma marca nova.
- **Refazer** (LR2, #318): segue tudo de novo a partir das mesmas marcas. As paradas já respondidas não se repetem.
- **Lados** (LP3 a LP5): o lutador 1 é o Aka, e o 2, o Shiro, nos trechos com ``lados`` igual a ``fita``. Nas marcas de
  antes disso, ``lados`` é nulo até a pessoa dizer quem é o Aka.
- **Trilha:** guarda só o número da pessoa em cada quadro. Os pontos do corpo continuam só no armazenamento, cifrados.
- **Sugestões** (LO2 e LO3): as mesmas regras de golpe da análise, sem mudança, no vídeo inteiro e só sobre os dois
  marcados. Cada uma leva os motivos de dúvida (LO4), sem porcentagem de certeza. A técnica é só sugestão (LO7).
- **Local do golpe** (LU4, #324): a estimativa de onde cada sugestão teria acertado o oponente, com a conta do legado. Só
  para mostrar na curadoria: não muda nenhuma regra.
- **Licença:** conferida em cada marca, acompanhamento e sugestão, como na extração.
"""

from __future__ import annotations

import json
import uuid
import zlib
from bisect import bisect_left
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, replace
from itertools import pairwise
from typing import Any, Literal

import senpai_kendo_rules as kr
from senpai_ai_engine.legacy_adapter import person_to_legacy
from senpai_ai_engine.measured import observed
from senpai_ai_engine.strikes import ImpactPoint, impact_point
from senpai_ai_engine.strikes.measured import AKA, DetectedStrike, detect_match_strikes_measured
from senpai_ai_engine.tracking import MarkedTracker
from senpai_schemas import Person, PoseFrame
from senpai_video_engine.reader import measure_fps
from senpai_video_engine.source import TIMESTAMPS_FROM_DECODER
from sqlalchemy import select, update

from senpai_backend.analises import interrupcoes, motor
from senpai_backend.analises.erros import ErroAnalise
from senpai_backend.armazenamento.cifra import ObjetoCorrompido
from senpai_backend.armazenamento.local import chave_extracao, contexto_extracao
from senpai_backend.laboratorio.erros import ErroLaboratorio
from senpai_backend.laboratorio.extracoes import Extracoes
from senpai_backend.midia import poses
from senpai_backend.models.laboratorio import LabAcompanhamento, LabExtracao, LabSugestao, LabTrilha, LabVideo

# Quadros acompanhados por chamada: três minutos de vídeo a 30 fps.
QUADROS_POR_CHAMADA = 5400
# Só estes pontos entram nas regras que acham o golpe; guardar os outros gastaria memória à toa num vídeo longo.
PONTOS_DO_GOLPE = ("RIGHT_WRIST", "LEFT_WRIST", "RIGHT_ELBOW", "RIGHT_SHOULDER", "RIGHT_HIP")
# Confiança mínima dos ombros e dos quadris para achar as costas, a mesma da medição da fita.
CONFIANCA_DO_TRONCO = 0.20
# O impacto cai num quadro lido; a folga é só para o arredondamento do instante.
FOLGA_DO_IMPACTO_MS = 1.0

Dupla = tuple[int | None, int | None]
Situacao = Literal["andando", "perdido", "pergunta", "concluido"]
Lados = Literal["fita", "sem-fita"]
Lado = Literal["aka", "shiro"]
Item = list[int | None]
NINGUEM: Item = [None, None, 0]


@dataclass(frozen=True)
class Trecho:
    """De uma marca até onde os lutadores foram seguidos a partir dela."""

    pedaco: int
    posicao: int
    ms: float
    lutadores: Dupla
    por: str
    em: str
    situacao: Situacao
    ate_pedaco: int
    ate_posicao: int
    ate_ms: float
    # Quem é cada lutador no último quadro seguido: é de onde o acompanhamento continua.
    atuais: Dupla
    perdidos: tuple[bool, bool] = (False, False)
    # Quem está em cena, mas encoberto.
    cobertos: tuple[bool, bool] = (False, False)
    # Na situação `pergunta`: quem, no último quadro seguido, pode ser o encoberto.
    candidato: int | None = None
    # Como se sabe o lado de cada um; nulo nas marcas de antes da #312.
    lados: Lados | None = None
    # Depois de refazer: daqui até a marca seguinte, a pessoa já aceitou que faltou um lutador.
    aceito_ms: float | None = None
    # A pessoa conferiu os lados nesta marca, depois do aviso da fita (LR5, #320).
    conferido: bool = False

    @classmethod
    def de(cls, dados: dict[str, Any]) -> Trecho:
        pares: dict[str, Any] = {c: tuple(dados[c]) for c in ("lutadores", "atuais", "perdidos", "cobertos") if c in dados}
        return cls(**(dados | pares))

    def trocado(self) -> Trecho:
        """O mesmo trecho com os dois lutadores trocados de número."""
        return replace(
            self,
            lutadores=self.lutadores[::-1],
            atuais=self.atuais[::-1],
            perdidos=self.perdidos[::-1],
            cobertos=self.cobertos[::-1],
        )

    def do_inicio(self) -> Trecho:
        """O mesmo trecho ainda por seguir, com a mesma marca."""
        ninguem = self.lutadores == (None, None)
        return replace(
            self,
            situacao="concluido" if ninguem else "andando",
            ate_pedaco=self.pedaco,
            ate_posicao=self.posicao,
            ate_ms=self.ms,
            atuais=self.lutadores,
            perdidos=(False, False),
            candidato=None,
            aceito_ms=self.ate_ms if self.situacao == "concluido" and any(self.perdidos) else None,
        )

    def na_marca(self, _: Item) -> Item:
        """O que fica na trilha, no quadro da marca."""
        return [*self.lutadores, 0]

    def sem_quem_faltou(self) -> Trecho:
        """A parada resolvida sem achar quem se perdeu ou o encoberto: o trecho acaba ali."""
        faltou = self.cobertos if self.situacao == "pergunta" else self.perdidos
        return replace(self, situacao="concluido", perdidos=faltou, candidato=None)

    @property
    def lugar(self) -> tuple[int, int]:
        return self.pedaco, self.posicao


@dataclass(frozen=True)
class Acompanhamento:
    extracao_id: uuid.UUID
    trechos: list[Trecho]
    sugestoes_em: Any

    @property
    def _atual(self) -> Trecho:
        andando = (t for t in self.trechos if t.situacao == "andando")
        parados = (t for t in self.trechos if t.situacao != "concluido")
        return next(andando, None) or next(parados, self.trechos[-1])

    @property
    def situacao(self) -> Situacao:
        """Primeiro segue o que falta; depois, a perda ou a pergunta mais cedo no vídeo espera a pessoa, mesmo com
        marcas adiante (#314)."""
        return self._atual.situacao

    @property
    def ate_ms(self) -> float:
        return self._atual.ate_ms

    @property
    def perdidos(self) -> tuple[bool, bool]:
        return self._atual.perdidos

    @property
    def pergunta(self) -> tuple[Literal[1, 2], int] | None:
        """Qual lutador falta (1 ou 2) e quem pode ser ele, no quadro em que o acompanhamento parou."""
        atual = self._atual
        if atual.situacao != "pergunta" or atual.candidato is None:
            return None
        return 1 if atual.cobertos[0] else 2, atual.candidato

    def lado(self, ms: float, lutador: int) -> Lado | None:
        """O lado do lutador no instante; nulo quando a fita não foi vista ou ainda não se perguntou."""
        trecho = next((t for t in reversed(self.trechos) if t.ms <= ms), None)
        if trecho is None or trecho.lados != "fita":
            return None
        return "aka" if lutador == 1 else "shiro"


@dataclass(frozen=True)
class QuadrosDoPedaco:
    pedaco: int
    proximo_ms: float | None
    quadros: list[PoseFrame]
    trilha: list[Item]
    alvos: dict[uuid.UUID, ImpactPoint]


def ler_acompanhamento(linha: LabAcompanhamento) -> Acompanhamento:
    return Acompanhamento(linha.extracao_id, [Trecho.de(t) for t in linha.trechos], linha.sugestoes_em)


def _observados(pessoa: Person | None, largura: int, altura: int) -> dict[str, Any] | None:
    legado = None if pessoa is None else person_to_legacy(pessoa, largura, altura)
    return None if legado is None else observed(legado.landmarks, legado.synthesized)


def _pontos(pessoa: Person | None, largura: int, altura: int) -> dict[str, Any] | None:
    """Os pontos observados que as regras do golpe leem, no formato delas."""
    vistos = _observados(pessoa, largura, altura)
    if not vistos:
        return None
    # `OUTROS` mantém o quadro como "com pose" quando nenhum dos cinco pontos foi visto, como nas regras.
    return {n: {"x": vistos[n]["x"], "y": vistos[n]["y"]} for n in PONTOS_DO_GOLPE if n in vistos} or {"OUTROS": {}}


def tronco(pessoa: Person, largura: int, altura: int) -> tuple[float, float, float, float] | None:
    """A caixa das costas, onde fica a fita, em frações da imagem; nulo sem os ombros e os quadris (LR3, #320)."""
    pontos = [pessoa.keypoints[i] for i in (5, 6, 11, 12)]
    if any(p.conf <= CONFIANCA_DO_TRONCO for p in pontos):
        return None
    corpo = pessoa.bbox[3] - pessoa.bbox[1]
    folga = 0.05 * corpo * altura / largura
    esquerda, topo = min(p.x for p in pontos) - folga, min(p.y for p in pontos[:2]) - 0.02 * corpo
    direita, base = max(p.x for p in pontos) + folga, max(p.y for p in pontos[2:])
    caixa = (max(esquerda, 0.0), max(topo, 0.0), min(direita, 1.0), min(base, 1.0))
    return caixa if caixa[0] < caixa[2] and caixa[1] < caixa[3] else None


def _trocar(item: Item) -> Item:
    um, dois, duvida = item
    return [dois, um, ((duvida or 0) & 1) * 2 + ((duvida or 0) >> 1)]


def _duvida(item: Item, lutador: int) -> bool:
    return bool((item[2] or 0) & lutador)


def motivos(golpe: DetectedStrike, lutador: int, trilha: Sequence[Item]) -> list[str]:
    """Por que a sugestão merece dúvida (LO4), do começo do golpe ao fim dele."""
    janela = trilha[golpe.start_frame : golpe.end_frame + 1]
    achados = (
        ("golpes-simultaneos", golpe.simultaneous),
        ("troca-possivel", any(_duvida(item, lutador) for item in janela)),
        ("lutador-perdido", any(item[lutador - 1] is None for item in janela)),
        ("tecnica-indefinida", golpe.strike_type is None),
    )
    return [motivo for motivo, vale in achados if vale]


class Lutadores(Extracoes):
    # --- Auxiliares ------------------------------------------------------------------------------------------------

    def _concluida(self, extracao_id: uuid.UUID, *, travar: bool = True) -> LabExtracao:
        """A extração com as poses prontas; ao mudar algo, travada na mesma ordem da retirada do vídeo."""
        self._exigir("lab_extracao", extracao_id)
        extracao = self._db.get(LabExtracao, extracao_id)
        if extracao is None:
            raise ErroLaboratorio("nao-encontrado")
        if travar:
            self._db.get(LabVideo, extracao.video_id, with_for_update=True)
            self._db.refresh(extracao, with_for_update=True)
        if extracao.situacao != "concluida":
            raise ErroLaboratorio("extracao-nao-concluida")
        self._conferir_licenca(extracao.video_id)
        return extracao

    def _ler_quadros(self, extracao: LabExtracao, pedaco: int) -> list[PoseFrame]:
        try:
            objeto = self._objetos.abrir(chave_extracao(extracao.id, pedaco), contexto_extracao(extracao.id))
            return motor.ler_quadros(poses.descomprimir(objeto.trechos()))
        except (FileNotFoundError, ObjetoCorrompido, zlib.error, ErroAnalise):
            raise ErroLaboratorio("poses-ilegiveis") from None

    def _primeiro_ms(self, extracao: LabExtracao, pedaco: int) -> float:
        """O instante do primeiro quadro do pedaço, lendo só o começo dele."""
        lido = b""
        try:
            objeto = self._objetos.abrir(chave_extracao(extracao.id, pedaco), contexto_extracao(extracao.id))
            try:
                for parte in poses.descomprimir(objeto.trechos()):
                    lido += parte
                    if b"\n" in lido:
                        break
            finally:
                objeto.fechar()
            return float(json.loads(lido.partition(b"\n")[0])["timestamp_ms"])
        except (FileNotFoundError, ObjetoCorrompido, zlib.error, ValueError, KeyError):
            raise ErroLaboratorio("poses-ilegiveis") from None

    def _trilha(self, extracao_id: uuid.UUID, pedaco: int, tamanho: int) -> list[Item]:
        """A trilha do pedaço com `tamanho` itens; o que falta é quadro sem ninguém."""
        linha = self._db.get(LabTrilha, (extracao_id, pedaco))
        guardada = [] if linha is None else linha.quadros[:tamanho]
        return [*guardada, *([NINGUEM] * (tamanho - len(guardada)))]

    def _gravar_trilha(self, extracao_id: uuid.UUID, pedaco: int, quadros: list[Item]) -> None:
        linha = self._db.get(LabTrilha, (extracao_id, pedaco))
        if linha is None:
            self._db.add(LabTrilha(extracao_id=extracao_id, pedaco=pedaco, quadros=quadros))
        else:
            linha.quadros = quadros

    def _mudar_trilha(
        self,
        extracao_id: uuid.UUID,
        de: tuple[int, int],
        ate: tuple[int, int] | None,
        mudar: Callable[[Item], Item],
    ) -> None:
        """Muda cada quadro da trilha de `de` até antes de `ate`, ou até o fim."""
        consulta = select(LabTrilha).where(LabTrilha.extracao_id == extracao_id, LabTrilha.pedaco >= de[0])
        for linha in self._db.scalars(consulta):
            if ate is not None and linha.pedaco > ate[0]:
                continue
            inicio = de[1] if linha.pedaco == de[0] else 0
            fim = ate[1] if ate is not None and linha.pedaco == ate[0] else len(linha.quadros)
            linha.quadros = [mudar(item) if inicio <= i < fim else item for i, item in enumerate(linha.quadros)]

    def _guardar(self, extracao: LabExtracao, trechos: list[Trecho], *, mesma_trilha: bool = False) -> Acompanhamento:
        """Grava os trechos. Se a trilha mudou, as sugestões de antes deixam de valer."""
        agora = self._agora()
        linha = self._db.get(LabAcompanhamento, extracao.id)
        if linha is None:
            linha = LabAcompanhamento(extracao_id=extracao.id)
            self._db.add(linha)
        linha.trechos = [asdict(t) for t in trechos]
        linha.atualizado_em = agora
        if mesma_trilha:
            self._db.flush()
            return ler_acompanhamento(linha)
        linha.sugestoes_em = None
        self._db.execute(
            update(LabSugestao)
            .where(LabSugestao.extracao_id == extracao.id, LabSugestao.substituida_em.is_(None))
            .values(substituida_em=agora)
        )
        self._db.flush()
        return ler_acompanhamento(linha)

    def _marcado(self, extracao_id: uuid.UUID) -> Acompanhamento:
        linha = self._db.get(LabAcompanhamento, extracao_id)
        if linha is None:
            raise ErroLaboratorio("sem-lutadores")
        return ler_acompanhamento(linha)

    # --- Casos de uso ----------------------------------------------------------------------------------------------

    def acompanhamentos(self) -> list[Acompanhamento]:
        self._exigir("lab_extracao")
        consulta = (
            select(LabAcompanhamento)
            .join(LabExtracao, LabExtracao.id == LabAcompanhamento.extracao_id)
            .where(LabExtracao.situacao == "concluida")
            .order_by(LabAcompanhamento.extracao_id)
        )
        return [ler_acompanhamento(linha) for linha in self._db.scalars(consulta)]

    def quadros(self, extracao_id: uuid.UUID, ms: float) -> QuadrosDoPedaco:
        """O pedaço que contém o instante, com as pessoas e quem é cada lutador em cada quadro."""
        extracao = self._concluida(extracao_id, travar=False)
        total = len(extracao.pedacos_sha256)
        # O último pedaço que começa até o instante; antes do primeiro quadro, o primeiro pedaço.
        antes, depois, proximo_ms = 0, total, None
        while depois - antes > 1:
            meio = (antes + depois) // 2
            inicio = self._primeiro_ms(extracao, meio)
            if inicio <= ms:
                antes = meio
            else:
                depois, proximo_ms = meio, inicio
        quadros = self._ler_quadros(extracao, antes)
        trilha = self._trilha(extracao_id, antes, len(quadros))
        return QuadrosDoPedaco(antes, proximo_ms, quadros, trilha, self._alvos(extracao_id, quadros, trilha))

    def _alvos(
        self, extracao_id: uuid.UUID, quadros: Sequence[PoseFrame], trilha: Sequence[Item]
    ) -> dict[uuid.UUID, ImpactPoint]:
        """Onde cada golpe sugerido deste pedaço teria acertado o oponente (LU4). As sugestões substituídas entram: a
        resposta dada a uma delas ainda pode ser corrigida."""
        if not quadros:
            return {}
        instantes = [q.timestamp_ms for q in quadros]
        consulta = select(LabSugestao).where(
            LabSugestao.extracao_id == extracao_id,
            LabSugestao.impacto_ms >= instantes[0] - FOLGA_DO_IMPACTO_MS,
            LabSugestao.impacto_ms <= instantes[-1] + FOLGA_DO_IMPACTO_MS,
        )
        alvos = {}
        for golpe in self._db.scalars(consulta):
            lugar = bisect_left(instantes, golpe.impacto_ms - FOLGA_DO_IMPACTO_MS)
            if lugar == len(instantes) or abs(instantes[lugar] - golpe.impacto_ms) > FOLGA_DO_IMPACTO_MS:
                continue
            quadro, oponente = quadros[lugar], trilha[lugar][2 - golpe.lutador]
            pessoa = None if oponente is None else quadro.persons[oponente]
            alvo = impact_point(golpe.tecnica, _observados(pessoa, quadro.width, quadro.height))
            if alvo is not None:
                alvos[golpe.id] = alvo
        return alvos

    def marcar(
        self,
        extracao_id: uuid.UUID,
        pedaco: int,
        posicao: int,
        lutadores: Dupla,
        cobertos: tuple[bool, bool] = (False, False),
        lados: Lados = "fita",
        conferido: bool = False,
    ) -> Acompanhamento:
        """Diz quem são os lutadores num quadro. Os dois nulos: daqui em diante, ninguém.

        `cobertos` só vale para quem não aparece, e com o outro à vista: é perto dele que o encoberto é procurado.
        """
        extracao = self._concluida(extracao_id)
        if pedaco >= len(extracao.pedacos_sha256):
            raise ErroLaboratorio("marca-invalida")
        quadros = self._ler_quadros(extracao, pedaco)
        presentes = [i for i in lutadores if i is not None]
        if posicao >= len(quadros) or any(i >= len(quadros[posicao].persons) for i in presentes):
            raise ErroLaboratorio("marca-invalida")
        if any(cobertos) and (not presentes or [i is None for i in lutadores] != list(cobertos)):
            raise ErroLaboratorio("marca-invalida")
        linha = self._db.get(LabAcompanhamento, extracao_id)
        trechos = [] if linha is None else ler_acompanhamento(linha).trechos
        if len(set(presentes)) != len(presentes) or not (presentes or trechos):
            raise ErroLaboratorio("marca-invalida")
        lugar = (pedaco, posicao)
        ms = quadros[posicao].timestamp_ms
        novo = Trecho(
            pedaco=pedaco,
            posicao=posicao,
            ms=ms,
            lutadores=lutadores,
            por=str(self._eu),
            em=self._agora().isoformat(),
            situacao="andando" if presentes else "concluido",
            ate_pedaco=pedaco,
            ate_posicao=posicao,
            ate_ms=ms,
            atuais=lutadores,
            cobertos=cobertos,
            lados=lados,
            conferido=conferido,
        )
        antes = [t for t in trechos if t.lugar < lugar]
        depois = [t for t in trechos if t.lugar > lugar]
        # A falta já aceita mais adiante continua aceita depois desta marca.
        if antes and (aceito := antes[-1].aceito_ms) is not None and aceito > ms:
            novo = replace(novo, aceito_ms=aceito)
        if antes and (antes[-1].ate_pedaco, antes[-1].ate_posicao) >= lugar:
            # O trecho anterior passava daqui: agora ele termina nesta marca, sem ninguém perdido.
            antes[-1] = replace(
                antes[-1],
                situacao="concluido",
                perdidos=(False, False),
                candidato=None,
                ate_pedaco=pedaco,
                ate_posicao=posicao,
                ate_ms=ms,
            )
        elif antes and antes[-1].situacao in ("perdido", "pergunta"):
            # A pessoa avançou e marcou: ela viu a parada, e até aqui faltou quem se perdeu ou o encoberto.
            antes[-1] = antes[-1].sem_quem_faltou()
        self._mudar_trilha(extracao_id, lugar, depois[0].lugar if depois else None, lambda _: NINGUEM)
        trilha = self._trilha(extracao_id, pedaco, len(quadros))
        trilha[posicao] = [*lutadores, 0]
        self._gravar_trilha(extracao_id, pedaco, trilha)
        self._auditar("lutadores_marcados", "lab_extracao", extracao_id)
        return self._guardar(extracao, [*antes, novo, *depois])

    def definir_lados(self, extracao_id: uuid.UUID, pedaco: int, posicao: int, aka: int | None) -> Acompanhamento:
        """Diz, numa marca já feita, qual lutador é o Aka; nulo quando não dá para ver a fita (LP4 e LP5).

        O lutador 1 é sempre o Aka: se era o 2, os dois trocam de número daquela marca até a seguinte.
        """
        extracao = self._concluida(extracao_id)
        trechos = self._marcado(extracao_id).trechos
        k = next((i for i, t in enumerate(trechos) if t.lugar == (pedaco, posicao)), None)
        if k is None:
            raise ErroLaboratorio("marca-invalida")
        trechos[k] = replace(trechos[k], lados="sem-fita" if aka is None else "fita")
        if aka == 2:
            trechos[k] = trechos[k].trocado()
            ate = trechos[k + 1].lugar if k + 1 < len(trechos) else None
            self._mudar_trilha(extracao_id, trechos[k].lugar, ate, _trocar)
        self._auditar("lutadores_marcados", "lab_extracao", extracao_id)
        return self._guardar(extracao, trechos, mesma_trilha=aka != 2)

    def acompanhar(self, extracao_id: uuid.UUID) -> Acompanhamento:
        """Segue os lutadores por mais um tanto de quadros. Sem nada a seguir, só devolve como está."""
        extracao = self._concluida(extracao_id)
        atual = self._marcado(extracao_id)
        if atual.situacao != "andando":
            return atual
        trechos = atual.trechos
        k = next(i for i, t in enumerate(trechos) if t.situacao == "andando")
        feito = self._seguir(extracao, trechos[k], trechos[k + 1].lugar if k + 1 < len(trechos) else None)
        parou = feito.situacao in ("perdido", "pergunta")
        aceito = feito.aceito_ms is not None and feito.ate_ms >= feito.aceito_ms
        trechos[k] = feito.sem_quem_faltou() if parou and aceito else feito
        return self._guardar(extracao, trechos)

    def refazer(self, extracao_id: uuid.UUID) -> Acompanhamento:
        """Volta ao começo de cada trecho, com as mesmas marcas e os mesmos lados. Quem segue é o `acompanhar`."""
        extracao = self._concluida(extracao_id)
        trechos = [t.do_inicio() for t in self._marcado(extracao_id).trechos]
        self._mudar_trilha(extracao_id, (0, 0), None, lambda _: NINGUEM)
        for t in trechos:
            self._mudar_trilha(extracao_id, t.lugar, (t.pedaco, t.posicao + 1), t.na_marca)
        self._auditar("lutadores_marcados", "lab_extracao", extracao_id)
        return self._guardar(extracao, trechos)

    def _seguir(self, extracao: LabExtracao, trecho: Trecho, fim: tuple[int, int] | None) -> Trecho:
        """Segue o trecho até a marca seguinte (`fim`), o fim do vídeo, um lutador perdido, alguém que pode ser o
        encoberto ou o limite da chamada."""
        rastreador = MarkedTracker()
        marcados = [i is not None for i in trecho.atuais]
        ultimo = len(extracao.pedacos_sha256) if fim is None else fim[0] + 1
        feitos = 0
        for pedaco in range(trecho.ate_pedaco, ultimo):
            quadros = self._ler_quadros(extracao, pedaco)
            trilha = self._trilha(extracao.id, pedaco, len(quadros))
            inicio = 0
            if pedaco == trecho.ate_pedaco:
                inicio = trecho.ate_posicao + 1
                rastreador.start(quadros[trecho.ate_posicao], trecho.atuais, trecho.cobertos)
            for posicao in range(inicio, fim[1] if fim is not None and pedaco == fim[0] else len(quadros)):
                quadro = quadros[posicao]
                feito = rastreador.follow(quadro)
                feitos += 1
                trilha[posicao] = [*feito.persons, feito.doubt[0] + 2 * feito.doubt[1]]
                trecho = replace(
                    trecho, ate_pedaco=pedaco, ate_posicao=posicao, ate_ms=quadro.timestamp_ms, atuais=feito.persons
                )
                perdidos = rastreador.lost(quadro.timestamp_ms)
                todos = all(p is not None for p, m in zip(feito.persons, marcados, strict=True) if m)
                situacao: Situacao | None = None
                if any(perdidos):
                    situacao = "perdido"
                elif rastreador.candidate is not None:
                    situacao = "pergunta"
                # Só para num quadro com todos os marcados: é dele que a próxima chamada continua.
                elif feitos >= QUADROS_POR_CHAMADA and todos and not rastreador.pending:
                    situacao = "andando"
                if situacao is not None:
                    self._gravar_trilha(extracao.id, pedaco, trilha)
                    candidato = rastreador.candidate if situacao == "pergunta" else None
                    return replace(trecho, situacao=situacao, perdidos=perdidos, candidato=candidato)
            self._gravar_trilha(extracao.id, pedaco, trilha)
        return replace(trecho, situacao="concluido")

    def sugerir(self, extracao_id: uuid.UUID) -> list[LabSugestao]:
        """Roda as regras de golpe sobre a trilha inteira. Com a trilha igual, devolve as que já existem."""
        extracao = self._concluida(extracao_id)
        atual = self._marcado(extracao_id)
        if atual.situacao != "concluido":
            raise ErroLaboratorio("acompanhamento-aberto")
        if atual.sugestoes_em is None:
            agora = self._agora()
            for sugestao in self._sugestoes(extracao, {t.lugar for t in atual.trechos}):
                sugestao.criada_em = agora
                self._db.add(sugestao)
            linha = self._db.get(LabAcompanhamento, extracao_id)
            assert linha is not None  # `_marcado` já leu
            linha.sugestoes_em = agora
            self._auditar("golpes_sugeridos", "lab_extracao", extracao_id)
            self._db.flush()
        return self._valendo(extracao_id)

    def lados(self, extracao_id: uuid.UUID, golpes: Sequence[LabSugestao]) -> list[Lado | None]:
        """De que lado é quem deu cada golpe."""
        linha = self._db.get(LabAcompanhamento, extracao_id)
        if linha is None:
            return [None] * len(golpes)
        acompanhamento = ler_acompanhamento(linha)
        return [acompanhamento.lado(g.impacto_ms, g.lutador) for g in golpes]

    def sugestoes(self, extracao_id: uuid.UUID) -> list[LabSugestao]:
        self._exigir("lab_extracao", extracao_id)
        if self._db.get(LabExtracao, extracao_id) is None:
            raise ErroLaboratorio("nao-encontrado")
        return self._valendo(extracao_id)

    def _valendo(self, extracao_id: uuid.UUID) -> list[LabSugestao]:
        consulta = (
            select(LabSugestao)
            .where(LabSugestao.extracao_id == extracao_id, LabSugestao.substituida_em.is_(None))
            .order_by(LabSugestao.impacto_ms, LabSugestao.lutador)
        )
        return list(self._db.scalars(consulta))

    def _sugestoes(self, extracao: LabExtracao, marcas: set[tuple[int, int]]) -> list[LabSugestao]:
        """As regras sobre a trilha inteira. Uma marca pode trocar a pessoa: o quadro antes dela fica sem pose, para o
        salto de um corpo para o outro não parecer um golpe."""
        instantes: list[float] = []
        trilha: list[Item] = []
        historicos: tuple[list[dict[str, Any] | None], list[dict[str, Any] | None]] = ([], [])
        for pedaco in range(len(extracao.pedacos_sha256)):
            quadros = self._ler_quadros(extracao, pedaco)
            itens = self._trilha(extracao.id, pedaco, len(quadros))
            trilha += itens
            for posicao, (quadro, item) in enumerate(zip(quadros, itens, strict=True)):
                if instantes and (pedaco, posicao) in marcas:
                    historicos[0][-1] = historicos[1][-1] = None
                instantes.append(quadro.timestamp_ms)
                for historico, indice in zip(historicos, item[:2], strict=True):
                    pessoa = None if indice is None else quadro.persons[indice]
                    historico.append(_pontos(pessoa, quadro.width, quadro.height))
        if not any(b > a for a, b in pairwise(instantes)):
            return []
        # Como na análise da luta (#252): a falta de quadros vira tempo sem pose, e o fps sai só do que tem imagem.
        faltas = interrupcoes.encontrar(instantes)
        abertos = interrupcoes.abrir_instantes(instantes, faltas)
        itens_abertos = [item or NINGUEM for item in interrupcoes.abrir(trilha, faltas)]
        um, dois = (interrupcoes.abrir(h, faltas) for h in historicos)
        fps, _, _ = measure_fps(abertos, None, 1, TIMESTAMPS_FROM_DECODER)
        assert fps is not None  # há ao menos dois instantes
        sugestoes = []
        for golpe in detect_match_strikes_measured(um, dois, fps, 0, len(abertos) - 1):
            lutador = 1 if golpe.attacker_id == AKA else 2
            sugestoes.append(
                LabSugestao(
                    extracao_id=extracao.id,
                    lutador=lutador,
                    inicio_ms=abertos[golpe.start_frame],
                    impacto_ms=abertos[golpe.impact_frame],
                    fim_ms=abertos[golpe.end_frame],
                    tecnica=golpe.strike_type,
                    motivos=motivos(golpe, lutador, itens_abertos),
                    regras=kr.__version__,
                )
            )
        return sugestoes
