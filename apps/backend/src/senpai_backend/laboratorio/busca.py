"""Busca de vídeos: canais encontrados, pedidos, chave do coletor, conta de download e ajustes (F09 entrega 2, #299).

O servidor nunca fala com o YouTube. Quem busca e baixa é o coletor, no computador do responsável.

- **`Busca`:** o que o administrador faz na tela.
- **`Coleta`:** o que o coletor faz com a chave dele (LI2). Ele age em nome de quem criou a chave, que precisa continuar
  administrador, com a conta ativa. Só alcança a busca aberta.
- **Autorização** (LH1, LH2): autorizar um canal cria a fonte e uma licença com as quatro garantias. Rejeitar retira as
  licenças. O canal só é baixado enquanto houver uma licença que permita treinar, conferida a cada pedido e de novo ao
  registrar o vídeo.
- **Vídeos do legado** (LI8): a autorização do canal libera também os vídeos dele que estavam bloqueados.
- **Conta** (LJ1 a LJ4): os cookies ficam cifrados, e só o coletor os recebe, com uma busca em andamento e algum canal
  para baixar. Nenhuma resposta ao administrador os traz.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from urllib.parse import unquote

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from senpai_backend.dojos import contexto
from senpai_backend.identidade import tokens
from senpai_backend.identidade.chaves import Chaves
from senpai_backend.laboratorio import cookies, regras
from senpai_backend.laboratorio.erros import ErroLaboratorio
from senpai_backend.laboratorio.servico import Laboratorio, NovaLicenca, NovoVideo, Quem
from senpai_backend.models.busca import (
    CHANNEL_HANDLE_MAX,
    CHANNEL_ID_PATTERN,
    SEARCH_OPEN,
    LabAjuste,
    LabBusca,
    LabCanal,
    LabCandidato,
    LabColetor,
    LabConta,
    LabRegulamento,
)
from senpai_backend.models.dominio import Usuario
from senpai_backend.models.identidade import AdministradorPlataforma
from senpai_backend.models.laboratorio import LabLicenca, LabVideo

# De canal ainda não autorizado, quantos vídeos ficam guardados como exemplo (LI9).
EXEMPLOS = 5
HISTORICO = 20
_LINHA = 1
_CANAL_URL = "https://www.youtube.com/channel/"
_LINK = re.compile(
    r"(?:https?://)?(?:www\.|m\.)?youtube\.com/(?:channel/(?P<id>[^/?#]+)|(?P<apelido>@[^/?#]+))(?:[/?#].*)?"
)
_ID = re.compile(CHANNEL_ID_PATTERN)
_APELIDO = re.compile(rf"@[\w.\-·]{{1,{CHANNEL_HANDLE_MAX - 1}}}")
_CONTEXTO_CONTA = b"senpai/lab-conta"


@dataclass(frozen=True)
class Ajustes:
    """Os padrões são as 15 consultas e os limites do legado (LH3, LI4 e LI5)."""

    consultas: list[str]
    resultados: int = 5
    videos_por_rodada: int = 3
    duracao_maxima_min: int = 20
    limite_gb: int = 10
    reserva_gb: int = 10


PADRAO = Ajustes(
    consultas=[
        "kendo world championship final",
        "kendo shiai all japan championship",
        "kendo kirikaeshi",
        "kendo suburi",
        "kendo kakari geiko",
        "kendo uchikomi geiko",
        "kendo ji geiko",
        "kendo nihon kendo kata",
        "kendo ashi sabaki",
        "kendo oji waza",
        "kendo shinsa exam",
        "kendo kihon practice",
        "bokuto ni yoru kendo kihon waza",
        "kendo waza geiko",
        "kendo yakusoku geiko",
    ]
)


@dataclass(frozen=True)
class Autorizacao:
    vale_ate: date | None
    referencia: str


@dataclass(frozen=True)
class CanalSituacao:
    canal: LabCanal
    # A licença que vale hoje; sem ela, o canal autorizado não é baixado.
    licenca: LabLicenca | None
    exemplos: list[LabCandidato]
    novos: int
    baixados: int


@dataclass(frozen=True)
class Achado:
    youtube_id: str
    titulo: str
    duracao_s: int | None
    canal_youtube_id: str
    canal_nome: str


@dataclass(frozen=True)
class Trabalho:
    busca: LabBusca
    ajustes: Ajustes
    autorizados: list[LabCanal]
    # Canais colados pelo apelido, ainda sem ID.
    a_identificar: list[LabCanal]
    tem_conta: bool


class _Buscas(Laboratorio):
    def __init__(self, db: Session, auth: Quem, agora: Callable[[], datetime], chaves: Chaves) -> None:
        super().__init__(db, auth, agora)
        self._chaves = chaves

    def _licencas_validas(self) -> dict[uuid.UUID, LabLicenca]:
        """Por fonte de canal, a licença mais nova que hoje permite treinar."""
        hoje = regras.dia(self._agora())
        consulta = (
            select(LabLicenca)
            .join(LabCanal, LabCanal.fonte_id == LabLicenca.fonte_id)
            .where(LabLicenca.retirada_em.is_(None))
            .order_by(LabLicenca.criada_em, LabLicenca.id)
        )
        exemplo = LabVideo(finalidade="treino")
        return {
            licenca.fonte_id: licenca
            for licenca in self._db.scalars(consulta)
            if not regras.motivos(exemplo, licenca, False, hoje)
        }

    def _canal(self, canal_id: uuid.UUID) -> LabCanal:
        canal = self._db.get(LabCanal, canal_id, with_for_update=True)
        if canal is None:
            raise ErroLaboratorio("nao-encontrado")
        return canal

    def _ajustes(self) -> Ajustes:
        linha = self._db.get(LabAjuste, _LINHA)
        if linha is None:
            return PADRAO
        return Ajustes(
            consultas=linha.consultas,
            resultados=linha.resultados,
            videos_por_rodada=linha.videos_por_rodada,
            duracao_maxima_min=linha.duracao_maxima_min,
            limite_gb=linha.limite_gb,
            reserva_gb=linha.reserva_gb,
        )

    def _busca_aberta(self) -> LabBusca | None:
        return self._db.scalar(select(LabBusca).where(LabBusca.situacao.in_(SEARCH_OPEN)).with_for_update())

    def _abrir_busca(self) -> LabBusca:
        busca = LabBusca(pedida_por=self._eu, pedida_em=self._agora())
        try:
            with self._db.begin_nested():
                self._db.add(busca)
        except IntegrityError:
            raise ErroLaboratorio("busca-aberta") from None
        self._auditar("busca_pedida", "lab_busca", busca.id)
        return busca


class Busca(_Buscas):
    # --- Canais ----------------------------------------------------------------------------------------------------

    def _situacoes_canais(self, canais: Sequence[LabCanal]) -> list[CanalSituacao]:
        validas = self._licencas_validas()
        ids = [canal.id for canal in canais]
        contagens: dict[tuple[uuid.UUID, str], int] = {}
        for canal_id, situacao, n in self._db.execute(
            select(LabCandidato.canal_id, LabCandidato.situacao, func.count())
            .where(LabCandidato.canal_id.in_(ids))
            .group_by(LabCandidato.canal_id, LabCandidato.situacao)
        ):
            contagens[canal_id, situacao] = n
        ordem = func.row_number().over(
            partition_by=LabCandidato.canal_id, order_by=(LabCandidato.encontrado_em, LabCandidato.id)
        )
        primeiros = select(LabCandidato.id, ordem.label("n")).where(LabCandidato.canal_id.in_(ids)).subquery()
        exemplos: dict[uuid.UUID, list[LabCandidato]] = {}
        for candidato in self._db.scalars(
            select(LabCandidato)
            .join(primeiros, primeiros.c.id == LabCandidato.id)
            .where(primeiros.c.n <= EXEMPLOS)
            .order_by(LabCandidato.canal_id, primeiros.c.n)
        ):
            exemplos.setdefault(candidato.canal_id, []).append(candidato)
        return [
            CanalSituacao(
                canal,
                validas.get(canal.fonte_id) if canal.situacao == "autorizado" and canal.fonte_id else None,
                exemplos.get(canal.id, []),
                contagens.get((canal.id, "novo"), 0),
                contagens.get((canal.id, "baixado"), 0),
            )
            for canal in canais
        ]

    def canais(self) -> list[CanalSituacao]:
        self._exigir("lab_canal")
        consulta = select(LabCanal).order_by(LabCanal.encontrado_em.desc(), LabCanal.id)
        return self._situacoes_canais(self._db.scalars(consulta).all())

    def colar_canal(self, endereco: str) -> CanalSituacao:
        """Um canal pelo link (LH1). Pelo apelido, o coletor descobre o ID na próxima busca."""
        self._exigir("lab_canal")
        achado = _LINK.fullmatch(unquote(endereco.strip()))
        youtube_id = achado["id"] if achado else None
        apelido = achado["apelido"].lower() if achado and achado["apelido"] else None
        if not (youtube_id and _ID.fullmatch(youtube_id)) and not (apelido and _APELIDO.fullmatch(apelido)):
            raise ErroLaboratorio("canal-invalido")
        canal = LabCanal(
            youtube_id=youtube_id, apelido=apelido, nome=apelido or str(youtube_id), encontrado_em=self._agora()
        )
        try:
            with self._db.begin_nested():
                self._db.add(canal)
        except IntegrityError:
            raise ErroLaboratorio("canal-repetido") from None
        self._auditar("canal_colado", "lab_canal", canal.id)
        return self._situacoes_canais([canal])[0]

    def autorizar_canal(self, canal_id: uuid.UUID, dados: Autorizacao) -> CanalSituacao:
        """Autoriza, renova ou volta atrás de uma rejeição. As quatro garantias já vêm conferidas pela rota."""
        self._exigir("lab_canal", canal_id)
        canal = self._canal(canal_id)
        if canal.youtube_id is None:
            raise ErroLaboratorio("canal-nao-identificado")
        hoje = regras.dia(self._agora())
        if dados.vale_ate is not None and dados.vale_ate < hoje:
            raise ErroLaboratorio("licenca-ja-vencida")
        if canal.fonte_id is None:
            canal.fonte_id = self.criar_fonte("youtube", canal.nome, _CANAL_URL + canal.youtube_id).id
        licenca = self.criar_licenca(
            canal.fonte_id,
            NovaLicenca(
                permite_treino=True,
                permite_comercial=True,
                vale_de=hoje,
                vale_ate=dados.vale_ate,
                sem_menores=True,
                filmados_autorizaram=True,
                referencia=dados.referencia,
            ),
        )
        self.aplicar_licenca(licenca.id)
        canal.situacao = "autorizado"
        canal.decidido_em = self._agora()
        canal.decidido_por = self._eu
        self._auditar("canal_autorizado", "lab_canal", canal.id)
        self._liberar_do_legado(canal.fonte_id)
        return self._situacoes_canais([canal])[0]

    def _liberar_do_legado(self, fonte_id: uuid.UUID) -> None:
        for video in self._db.scalars(
            select(LabVideo)
            .where(
                LabVideo.fonte_id == fonte_id,
                LabVideo.retirado_em.is_(None),
                LabVideo.liberado_em.is_(None),
                func.app.video_no_legado(LabVideo.youtube_id),
            )
            .with_for_update()
        ).all():
            self.liberar_video(video.id)

    def rejeitar_canal(self, canal_id: uuid.UUID) -> CanalSituacao:
        """Retira as licenças, o que bloqueia os vídeos já baixados, e esquece os que não foram (LI9)."""
        self._exigir("lab_canal", canal_id)
        canal = self._canal(canal_id)
        if canal.situacao != "rejeitado":
            canal.situacao = "rejeitado"
            canal.decidido_em = self._agora()
            canal.decidido_por = self._eu
            if canal.fonte_id is not None:
                vigentes = select(LabLicenca.id).where(
                    LabLicenca.fonte_id == canal.fonte_id, LabLicenca.retirada_em.is_(None)
                )
                for licenca_id in self._db.scalars(vigentes).all():
                    self.retirar_licenca(licenca_id)
            self._db.execute(
                delete(LabCandidato).where(LabCandidato.canal_id == canal.id, LabCandidato.situacao != "baixado")
            )
            self._auditar("canal_rejeitado", "lab_canal", canal.id)
        return self._situacoes_canais([canal])[0]

    # --- Pedidos de busca ------------------------------------------------------------------------------------------

    def buscas(self) -> list[LabBusca]:
        self._exigir("lab_busca")
        consulta = select(LabBusca).order_by(LabBusca.pedida_em.desc(), LabBusca.id).limit(HISTORICO)
        return list(self._db.scalars(consulta))

    def pedir_busca(self) -> LabBusca:
        self._exigir("lab_busca")
        if self._coletor() is None:
            raise ErroLaboratorio("coletor-sem-chave")
        return self._abrir_busca()

    def cancelar_busca(self, busca_id: uuid.UUID) -> LabBusca:
        self._exigir("lab_busca", busca_id)
        busca = self._db.get(LabBusca, busca_id, with_for_update=True)
        if busca is None:
            raise ErroLaboratorio("nao-encontrado")
        if busca.situacao not in SEARCH_OPEN:
            raise ErroLaboratorio("busca-encerrada")
        busca.situacao = "cancelada"
        busca.encerrada_em = self._agora()
        self._auditar("busca_cancelada", "lab_busca", busca.id)
        return busca

    # --- Ajustes ---------------------------------------------------------------------------------------------------

    def ajustes(self) -> Ajustes:
        self._exigir("lab_ajuste")
        return self._ajustes()

    def ajustar(self, novos: Ajustes) -> Ajustes:
        self._exigir("lab_ajuste")
        valores = vars(novos)
        self._db.execute(
            insert(LabAjuste).values(id=_LINHA, **valores).on_conflict_do_update(index_elements=["id"], set_=valores)
        )
        self._auditar("ajustes_mudados", "lab_ajuste", None)
        return novos

    # --- Chave do coletor (LI2) ------------------------------------------------------------------------------------

    def _coletor(self) -> LabColetor | None:
        return self._db.scalar(select(LabColetor).where(LabColetor.cancelada_em.is_(None)).with_for_update())

    def coletor(self) -> LabColetor | None:
        self._exigir("lab_coletor")
        return self._coletor()

    def criar_chave(self) -> tuple[LabColetor, str]:
        """Uma chave nova, mostrada só agora. A anterior deixa de valer."""
        self._exigir("lab_coletor")
        self._cancelar_chave()
        chave, resumo = tokens.novo()
        coletor = LabColetor(chave_sha256=resumo, criada_por=self._eu, criada_em=self._agora())
        self._db.add(coletor)
        self._db.flush()
        self._auditar("chave_criada", "lab_coletor", coletor.id)
        return coletor, chave

    def cancelar_chave(self) -> None:
        self._exigir("lab_coletor")
        if not self._cancelar_chave():
            raise ErroLaboratorio("nao-encontrado")

    def _cancelar_chave(self) -> bool:
        atual = self._coletor()
        if atual is None:
            return False
        atual.cancelada_em = self._agora()
        self._auditar("chave_cancelada", "lab_coletor", atual.id)
        return True

    # --- Conta de download (LJ) ------------------------------------------------------------------------------------

    def conta(self) -> LabConta | None:
        self._exigir("lab_conta")
        return self._db.get(LabConta, _LINHA)

    def guardar_conta(self, arquivo: str) -> LabConta:
        self._exigir("lab_conta")
        agora = self._agora()
        limpo = cookies.filtrar(arquivo, agora)
        valores = {
            "cookies": self._chaves.cifrar_conta(limpo.encode("utf-8"), _CONTEXTO_CONTA),
            "situacao": "nao-testada",
            "situacao_em": None,
            "enviada_por": self._eu,
            "enviada_em": agora,
        }
        self._db.execute(
            insert(LabConta).values(id=_LINHA, **valores).on_conflict_do_update(index_elements=["id"], set_=valores)
        )
        self._auditar("conta_guardada", "lab_conta", None)
        return self._db.get_one(LabConta, _LINHA, populate_existing=True)

    def apagar_conta(self) -> None:
        self._exigir("lab_conta")
        conta = self._db.get(LabConta, _LINHA)
        if conta is None:
            raise ErroLaboratorio("nao-encontrado")
        self._db.delete(conta)
        self._auditar("conta_apagada", "lab_conta", None)

    # --- Regulamentos (LI10) ---------------------------------------------------------------------------------------

    def regulamentos(self) -> list[LabRegulamento]:
        self._exigir("lab_regulamento")
        return list(self._db.scalars(select(LabRegulamento).order_by(LabRegulamento.codigo)))


def abrir_coleta(db: Session, chave: str, agora: Callable[[], datetime], chaves: Chaves) -> Coleta:
    """O coletor pela chave. Age como quem a criou, só enquanto essa pessoa é administradora, com a conta ativa."""
    achado = db.execute(
        text("SELECT coletor_id, usuario_id FROM app.coletor_da_chave(:h)"), {"h": tokens.resumo(chave)}
    ).one_or_none()
    if achado is None:
        raise ErroLaboratorio("chave-invalida")
    contexto.declarar_usuario(db, achado.usuario_id)
    usuario = db.get(Usuario, achado.usuario_id)
    if usuario is None or usuario.situacao != "ativa" or db.get(AdministradorPlataforma, usuario.id) is None:
        raise ErroLaboratorio("chave-invalida")
    db.execute(update(LabColetor).where(LabColetor.id == achado.coletor_id).values(usada_em=agora()))
    return Coleta(db, _Dono(usuario), agora, chaves)


@dataclass(frozen=True)
class _Dono:
    usuario: Usuario


class Coleta(_Buscas):
    def proxima(self, agendada: bool) -> Trabalho | None:
        """A busca aberta, para começar ou continuar. A rodada agendada abre uma, se não houver (LI3)."""
        busca = self._busca_aberta()
        if busca is None:
            if not agendada:
                return None
            busca = self._abrir_busca()
        if busca.situacao == "pedida":
            busca.situacao = "andando"
            busca.iniciada_em = self._agora()
        a_identificar = select(LabCanal).where(LabCanal.youtube_id.is_(None), LabCanal.situacao == "aguardando")
        return Trabalho(
            busca,
            self._ajustes(),
            [canal for canal, _ in self._para_baixar()],
            list(self._db.scalars(a_identificar.order_by(LabCanal.encontrado_em, LabCanal.id))),
            self._db.get(LabConta, _LINHA) is not None,
        )

    def _para_baixar(self) -> list[tuple[LabCanal, LabLicenca]]:
        validas = self._licencas_validas()
        canais = self._db.scalars(
            select(LabCanal).where(LabCanal.situacao == "autorizado").order_by(LabCanal.encontrado_em, LabCanal.id)
        )
        return [(canal, validas[canal.fonte_id]) for canal in canais if canal.fonte_id in validas]

    def _andando(self, busca_id: uuid.UUID) -> LabBusca:
        """A busca em andamento, travada. Cancelada na tela, ela para o coletor no próximo pedido."""
        busca = self._db.get(LabBusca, busca_id, with_for_update=True)
        if busca is None:
            raise ErroLaboratorio("nao-encontrado")
        if busca.situacao != "andando":
            raise ErroLaboratorio("busca-encerrada")
        return busca

    def achados(self, busca_id: uuid.UUID, itens: Sequence[Achado]) -> LabBusca:
        """Guarda os canais e os vídeos novos. De canal rejeitado, nada; de canal em espera, só exemplos (LI9)."""
        busca = self._andando(busca_id)
        agora = self._agora()
        for item in itens:
            criado = self._db.scalar(
                insert(LabCanal)
                .values(youtube_id=item.canal_youtube_id, nome=item.canal_nome, encontrado_em=agora)
                .on_conflict_do_nothing(index_elements=["youtube_id"])
                .returning(LabCanal.id)
            )
            busca.canais_novos += criado is not None
            canal = self._db.scalars(select(LabCanal).where(LabCanal.youtube_id == item.canal_youtube_id)).one()
            if canal.situacao == "rejeitado":
                continue
            # Já registrado por outro caminho, como a pasta: não há o que baixar.
            if self._db.scalar(select(LabVideo.id).where(LabVideo.youtube_id == item.youtube_id)) is not None:
                continue
            if canal.situacao == "aguardando":
                guardados = select(func.count()).where(LabCandidato.canal_id == canal.id)
                if (self._db.scalar(guardados) or 0) >= EXEMPLOS:
                    continue
            novo = self._db.scalar(
                insert(LabCandidato)
                .values(
                    canal_id=canal.id,
                    youtube_id=item.youtube_id,
                    titulo=item.titulo,
                    duracao_s=item.duracao_s,
                    encontrado_em=agora,
                )
                .on_conflict_do_nothing(index_elements=["youtube_id"])
                .returning(LabCandidato.id)
            )
            busca.videos_novos += novo is not None
        return busca

    def identificar(self, busca_id: uuid.UUID, canal_id: uuid.UUID, youtube_id: str, nome: str) -> None:
        """O ID do canal colado pelo apelido. Se ele já era conhecido, fica só o registro mais antigo."""
        self._andando(busca_id)
        canal = self._canal(canal_id)
        if canal.youtube_id is not None or canal.situacao != "aguardando":
            raise ErroLaboratorio("canal-ja-identificado")
        outro = self._db.scalar(select(LabCanal).where(LabCanal.youtube_id == youtube_id).with_for_update())
        if outro is None:
            canal.youtube_id = youtube_id
            canal.nome = nome
            return
        apelido = canal.apelido
        self._db.delete(canal)
        self._db.flush()
        outro.apelido = apelido

    def downloads(self, busca_id: uuid.UUID) -> list[LabCandidato]:
        """O que falta baixar nesta rodada, dentro dos limites (LH3)."""
        busca = self._andando(busca_id)
        ajustes = self._ajustes()
        vagas = ajustes.videos_por_rodada - busca.baixados
        canais = [canal.id for canal, _ in self._para_baixar()]
        if vagas <= 0 or not canais:
            return []
        consulta = (
            select(LabCandidato)
            .where(
                LabCandidato.canal_id.in_(canais),
                LabCandidato.situacao == "novo",
                func.coalesce(LabCandidato.duracao_s, 0) <= ajustes.duracao_maxima_min * 60,
            )
            .order_by(LabCandidato.encontrado_em, LabCandidato.id)
            .limit(vagas)
        )
        return list(self._db.scalars(consulta))

    def _candidato(self, candidato_id: uuid.UUID) -> LabCandidato:
        candidato = self._db.get(LabCandidato, candidato_id, with_for_update=True)
        if candidato is None:
            raise ErroLaboratorio("nao-encontrado")
        return candidato

    def baixado(self, busca_id: uuid.UUID, candidato_id: uuid.UUID, sha256: str, tamanho_bytes: int) -> uuid.UUID:
        """Registra o vídeo baixado com a licença do canal. Repetir o mesmo aviso não muda nada."""
        busca = self._andando(busca_id)
        candidato = self._candidato(candidato_id)
        if candidato.situacao == "baixado":
            existente = self._db.scalar(select(LabVideo).where(LabVideo.youtube_id == candidato.youtube_id))
            if existente is None or existente.sha256 != sha256:
                raise ErroLaboratorio("video-repetido")
            return existente.id
        licenca = next((lic for canal, lic in self._para_baixar() if canal.id == candidato.canal_id), None)
        if licenca is None:
            raise ErroLaboratorio("canal-nao-autorizado")
        situacao = self.registrar_video(
            NovoVideo(licenca.fonte_id, licenca.id, sha256, tamanho_bytes, candidato.youtube_id, "treino")
        )
        if "bloqueado-no-legado" in situacao.motivos:
            self.liberar_video(situacao.video.id)
        candidato.situacao = "baixado"
        candidato.falha = None
        busca.baixados += 1
        return situacao.video.id

    def falhou(self, busca_id: uuid.UUID, candidato_id: uuid.UUID, falha: str) -> None:
        self._andando(busca_id)
        candidato = self._candidato(candidato_id)
        if candidato.situacao == "baixado":
            raise ErroLaboratorio("video-repetido")
        candidato.situacao = "falhou"
        candidato.falha = falha

    def cookies(self, busca_id: uuid.UUID) -> str:
        """Os cookies, só com uma busca em andamento e algum canal para baixar (LJ1). Cada entrega fica na auditoria."""
        self._andando(busca_id)
        if not self._para_baixar():
            raise ErroLaboratorio("canal-nao-autorizado")
        conta = self._db.get(LabConta, _LINHA)
        if conta is None:
            raise ErroLaboratorio("nao-encontrado")
        self._auditar("conta_entregue", "lab_conta", None)
        return self._chaves.decifrar_conta(conta.cookies, _CONTEXTO_CONTA).decode("utf-8")

    def conta_usada(self, busca_id: uuid.UUID, funcionou: bool) -> None:
        self._andando(busca_id)
        conta = self._db.get(LabConta, _LINHA, with_for_update=True)
        if conta is None:
            raise ErroLaboratorio("nao-encontrado")
        conta.situacao = "funcionando" if funcionou else "recusada"
        conta.situacao_em = self._agora()

    def regulamento(self, codigo: str, sha256: str, tamanho_bytes: int) -> LabRegulamento:
        agora = self._agora()
        atual = self._db.get(LabRegulamento, codigo, with_for_update=True)
        if atual is None:
            atual = LabRegulamento(codigo=codigo, sha256=sha256, tamanho_bytes=tamanho_bytes)
            self._db.add(atual)
        elif atual.sha256 != sha256:
            atual.sha256 = sha256
            atual.tamanho_bytes = tamanho_bytes
            atual.mudou_em = agora
        atual.conferido_em = agora
        self._db.flush()
        return atual

    def encerrar(self, busca_id: uuid.UUID, aviso: str | None) -> LabBusca:
        busca = self._andando(busca_id)
        busca.situacao = "concluida" if aviso is None else "interrompida"
        busca.aviso = aviso
        busca.encerrada_em = self._agora()
        self._auditar("busca_encerrada", "lab_busca", busca.id)
        return busca
