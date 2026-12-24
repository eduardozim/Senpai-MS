"""Trabalhador da fila: reserva, executa e encerra as tarefas de análise (F06-06, #114; S1 a S5, S7, S8 e S10).

- **Reserva** (S1): `app.reservar_tarefa` devolve só o ID, o dojo e o solicitante. Depois, a transação declara o
  contexto do RLS com eles, e o trabalhador age em nome de quem pediu, sem ver outro dojo.
- **Controle** (S3 e S5): antes de cada lote de quadros, o trabalhador renova a reserva por 60 s, grava o progresso
  e confere o cancelamento e o tempo máximo (30 min por tentativa). Se a reserva já não for sua (venceu e outro
  trabalhador pegou), para sem gravar nada.
- **Falhas** (S3): erro do banco ou do disco é passageiro: a tarefa volta à fila com espera de 30 s, 2 min e 8 min,
  até 3 tentativas. Conteúdo recusado é definitivo: a tarefa falha na hora, com o código (`erros.FALHAS`). Uma
  exceção inesperada também é definitiva (`erro-interno`): repetir não conserta um defeito.
- **Gravação** (S8): a análise, os eventos e as avaliações entram numa transação só, com a tarefa concluída. Cada
  golpe avaliado vira um `evento` com a sua `avaliacao` (o documento `strike-evaluation.v2`, imutável); golpe de
  tipo indeterminado vira evento sem avaliação. O treino fica só no documento.
- **Log** (S10): uma linha JSON por tarefa encerrada, com o ID, a situação, o código da falha e, se houve, o tipo
  da exceção. Nunca keypoints, notas, nomes ou mensagens.
- **Tarefas de IA** (SenpAI Mobile A3 + A4, Senpai_Mobile_Android#3; ADR 0013): `ia-ficha` e `ia-leitura` também
  são da conta. O trabalhador declara o titular e chama `preparacao.ia.execucao` com o provedor configurado; o
  resultado validado entra na tarefa concluída. Provedor fora do ar é passageiro, como erro de disco. Desde a A4b
  (Senpai_Mobile_Android#4), a reserva de uma tarefa de IA é renovada por 6 min (`RESERVA_IA`), porque uma chamada ao
  provedor real dura até 240 s e não há como renovar no meio dela.
- **Tarefas da conta** (F06-07c2, #118): exportação e exclusão não têm dojo. O trabalhador declara o titular como
  usuário do RLS e chama `privacidade.trabalho`. As falhas seguem as mesmas regras; a auditoria usa o tipo da tarefa
  (`exportacao.falhou`, `exclusao.falhou`).
"""

from __future__ import annotations

import hashlib
import json
import logging
import sys
import threading
import uuid
import zlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select, text, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from senpai_backend import auditoria
from senpai_backend.analises import motor, perfis
from senpai_backend.analises.erros import ErroAnalise
from senpai_backend.armazenamento.cifra import ObjetoCorrompido
from senpai_backend.armazenamento.local import ArmazenamentoLocal, contexto_pose
from senpai_backend.dojos import contexto
from senpai_backend.midia import poses
from senpai_backend.models.dominio import (
    IA_TASK_KINDS,
    Analise,
    Avaliacao,
    Evento,
    PerfilRegraVersao,
    PoseRef,
    SessaoAnalise,
    Tarefa,
    Video,
)
from senpai_backend.preparacao.ia import execucao
from senpai_backend.preparacao.ia.provedor import ProvedorLlm
from senpai_backend.privacidade import trabalho

RESERVA = timedelta(seconds=60)
# Tarefa de IA (A4b): uma chamada ao provedor dura até 240 s, sem como renovar a reserva no meio.
RESERVA_IA = timedelta(minutes=6)
TEMPO_MAXIMO = timedelta(minutes=30)
ESPERA_BASE = timedelta(seconds=30)
LOGGER = "senpai.trabalhador"
logger = logging.getLogger(LOGGER)

_RESERVAR = text("SELECT * FROM app.reservar_tarefa(:agora, :segundos)")


class _SaidaPadrao(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        sys.stdout.write(self.format(record) + "\n")
        sys.stdout.flush()


def configurar_log() -> None:
    if not any(isinstance(h, _SaidaPadrao) for h in logger.handlers):
        logger.addHandler(_SaidaPadrao())
    logger.setLevel(logging.INFO)
    logger.propagate = False


def _registrar(**campos: object) -> None:
    logger.info(json.dumps(campos, ensure_ascii=False, default=str))


@dataclass(frozen=True)
class Reserva:
    tarefa_id: uuid.UUID
    dojo_id: uuid.UUID | None  # nulo nas tarefas da conta (F06-07c2)
    solicitante_id: uuid.UUID


class Cancelada(Exception):
    """O solicitante pediu o cancelamento."""


class ReservaPerdida(Exception):
    """A reserva venceu e a tarefa já não é deste trabalhador."""


def reservar(db: Session, agora: datetime) -> Reserva | None:
    linha = db.execute(_RESERVAR, {"agora": agora, "segundos": int(RESERVA.total_seconds())}).first()
    db.commit()
    return None if linha is None else Reserva(*linha)


def espera(tentativa: int) -> timedelta:
    """30 s, 2 min, 8 min..."""
    return ESPERA_BASE * int(4 ** (tentativa - 1))


class Controle:
    """Renova a reserva, grava o progresso e confere cancelamento e tempo (antes de cada lote)."""

    def __init__(
        self,
        db: Session,
        tarefa_id: uuid.UUID,
        tentativa: int,
        agora: Callable[[], datetime],
        reserva: timedelta = RESERVA,
    ) -> None:
        self._db = db
        self._reserva = reserva
        self._tarefa_id = tarefa_id
        self._tentativa = tentativa
        self._agora = agora
        self._inicio = agora()

    def raise_if_cancelled(self, frames_read: int = 0) -> None:
        agora = self._agora()
        if agora - self._inicio > TEMPO_MAXIMO:
            raise ErroAnalise("tempo-esgotado")
        linha = self._db.execute(
            update(Tarefa)
            .where(
                Tarefa.id == self._tarefa_id,
                Tarefa.situacao == "executando",
                Tarefa.tentativas == self._tentativa,
            )
            .values(reservada_ate=agora + self._reserva, progresso=frames_read)
            .returning(Tarefa.cancelamento_pedido_em)
        ).first()
        self._db.commit()
        if linha is None:
            raise ReservaPerdida
        if linha[0] is not None:
            raise Cancelada


def _quadros(armazenamento: ArmazenamentoLocal, pose: PoseRef) -> list[Any]:
    """Decifra e descomprime os keypoints e confere o SHA-256 do NDJSON, gravado no envio."""
    resumo = hashlib.sha256()

    def trechos() -> Iterator[bytes]:
        guardado = armazenamento.abrir(pose.storage_ref, contexto_pose(pose.id)).trechos()
        for trecho in poses.descomprimir(guardado):
            resumo.update(trecho)
            yield trecho

    try:
        quadros = motor.ler_quadros(trechos())
    except (FileNotFoundError, ObjetoCorrompido, zlib.error):
        raise ErroAnalise("keypoints-indisponiveis") from None
    if resumo.hexdigest() != pose.sha256:
        raise ErroAnalise("keypoints-indisponiveis")
    return quadros


def _eventos(documento: dict[str, Any], analise: Analise, perfil_id: uuid.UUID) -> list[object]:
    linhas: list[object] = []
    for golpe in documento["strikes"]:
        avaliacao = golpe["evaluation"]
        evento = Evento(
            id=uuid.uuid4(),
            dojo_id=analise.dojo_id,
            analise_id=analise.id,
            tipo="golpe",
            quadro=avaliacao["frames"]["impact"],
            instante_ms=avaliacao["timestamps_ms"]["impact"],
            dados={
                "evaluation_id": avaliacao["evaluation_id"],
                "attacker_id": avaliacao["attacker_id"],
                "strike_type": avaliacao["strike_type"],
            },
        )
        linhas.append(evento)
        linhas.append(
            Avaliacao(
                id=uuid.uuid4(),
                dojo_id=analise.dojo_id,
                evento_id=evento.id,
                perfil_id=perfil_id,
                esquema=avaliacao["schema_version"],
                veredito=avaliacao["decision"]["status"],
                pilares=avaliacao,
            )
        )
    for golpe in documento["undetermined"]:
        linhas.append(
            Evento(
                id=uuid.uuid4(),
                dojo_id=analise.dojo_id,
                analise_id=analise.id,
                tipo="golpe_indeterminado",
                quadro=golpe["frames"]["impact"],
                instante_ms=golpe["timestamps_ms"]["impact"],
                dados={"attacker_id": golpe["attacker_id"], "reason": golpe["reason"]},
            )
        )
    return linhas


class Trabalhador:
    def __init__(
        self,
        fabrica: sessionmaker[Session],
        armazenamento: ArmazenamentoLocal,
        agora: Callable[[], datetime],
        provedor: ProvedorLlm | None = None,
    ) -> None:
        """`fabrica` precisa do contexto do RLS instalado (`contexto.instalar`). Sem `provedor`, a IA fica desligada."""
        self._fabrica = fabrica
        self._armazenamento = armazenamento
        self._agora = agora
        self._provedor = provedor

    def executar_uma(self) -> bool:
        """Reserva e executa uma tarefa. Devolve False se a fila estava vazia."""
        with self._fabrica() as db:
            reserva = reservar(db, self._agora())
        if reserva is None:
            return False
        with self._fabrica() as db:
            contexto.declarar_usuario(db, reserva.solicitante_id)
            contexto.declarar_dojo(db, reserva.dojo_id)
            if reserva.dojo_id is None:
                # Tarefa da conta: o trabalhador age em nome do titular (o responsável pode ter pedido pelo menor).
                titular = db.scalars(select(Tarefa.titular_id).where(Tarefa.id == reserva.tarefa_id)).one()
                assert titular is not None
                contexto.declarar_usuario(db, titular)
            self._executar(db, reserva)
        return True

    def rodar(self, parar: threading.Event, intervalo: float = 1.0) -> None:
        """Executa até `parar`. Fila vazia ou banco fora do ar: espera `intervalo` segundos."""
        while not parar.is_set():
            try:
                trabalhou = self.executar_uma()
            except SQLAlchemyError as exc:
                _registrar(evento="fila-indisponivel", excecao=type(exc).__name__)
                trabalhou = False
            if not trabalhou:
                parar.wait(intervalo)

    # --- Execução --------------------------------------------------------------------------------------------

    def _executar(self, db: Session, reserva: Reserva) -> None:
        tarefa = db.get_one(Tarefa, reserva.tarefa_id)
        tentativa = tarefa.tentativas
        tipo = tarefa.tipo
        try:
            if tipo == "analise":
                self._analisar(db, tarefa, tentativa)
            elif tipo in IA_TASK_KINDS:
                self._ia(db, tarefa, tentativa)
            else:
                self._da_conta(db, tarefa, tentativa)
        except ReservaPerdida:
            db.rollback()
            _registrar(evento="reserva-perdida", tarefa_id=reserva.tarefa_id)
        except Cancelada:
            db.rollback()
            self._encerrar(db, reserva, tentativa, "cancelada", None, f"{tipo}.cancelada")
        except ErroAnalise as erro:
            db.rollback()
            self._encerrar(db, reserva, tentativa, "falhou", erro.codigo, f"{tipo}.falhou")
        except (SQLAlchemyError, OSError) as exc:
            db.rollback()
            self._repetir(db, reserva, tentativa, type(exc).__name__, tipo)
        except Exception as exc:  # noqa: BLE001 - defeito: definitivo, e o log guarda só o tipo
            db.rollback()
            self._encerrar(db, reserva, tentativa, "falhou", "erro-interno", f"{tipo}.falhou", type(exc).__name__)

    def _concluir(self, db: Session, tarefa_id: uuid.UUID, tentativa: int, **valores: object) -> None:
        """Conclui a tarefa na transação aberta; `ReservaPerdida` se ela já não é deste trabalhador."""
        alterou = db.execute(
            update(Tarefa)
            .where(Tarefa.id == tarefa_id, Tarefa.situacao == "executando", Tarefa.tentativas == tentativa)
            .values(situacao="concluida", reservada_ate=None, concluida_em=self._agora(), **valores)
            .returning(Tarefa.id)
        ).first()
        if alterou is None:
            raise ReservaPerdida

    def _da_conta(self, db: Session, tarefa: Tarefa, tentativa: int) -> None:
        tarefa_id = tarefa.id

        def concluir() -> None:
            self._concluir(db, tarefa_id, tentativa)

        if tarefa.tipo == "exportacao":
            controle = Controle(db, tarefa_id, tentativa, self._agora)
            trabalho.exportar(db, self._armazenamento, tarefa, controle.raise_if_cancelled, concluir, self._agora)
        else:
            trabalho.excluir(db, self._armazenamento, tarefa, concluir, self._agora)
        db.commit()
        _registrar(evento="tarefa", tarefa_id=tarefa_id, situacao="concluida")

    def _ia(self, db: Session, tarefa: Tarefa, tentativa: int) -> None:
        tarefa_id, tipo = tarefa.id, tarefa.tipo
        controle = Controle(db, tarefa_id, tentativa, self._agora, RESERVA_IA)

        def concluir(resultado: dict[str, Any]) -> None:
            self._concluir(db, tarefa_id, tentativa, resultado=resultado)

        execucao.executar(
            db, self._armazenamento, self._provedor, tarefa, controle.raise_if_cancelled, concluir, self._agora
        )
        auditoria.registrar(db, f"{tipo}.concluida", ator_id=None, alvo_tipo="tarefa", alvo_id=tarefa_id)
        db.commit()
        _registrar(evento="tarefa", tarefa_id=tarefa_id, situacao="concluida")

    def _fundir(self, db: Session, tarefa: Tarefa, tentativa: int) -> None:
        """Análise fundida dos ângulos da luta (F08-05a, #219), com os valores guardados no pedido (F3)."""
        parametros = tarefa.parametros
        sessao = db.get_one(SessaoAnalise, uuid.UUID(parametros["sessao_id"]))
        perfil = db.get_one(PerfilRegraVersao, uuid.UUID(parametros["perfil_id"]))
        angulos = []
        modelos = set()
        for numero, fonte in enumerate(parametros["fontes"], start=1):
            pose = db.get(PoseRef, uuid.UUID(fonte["pose_id"]))
            if pose is None:
                raise ErroAnalise("keypoints-indisponiveis")
            video = db.get_one(Video, uuid.UUID(fonte["video_id"]))
            modelos.add(pose.modelo_sha256)
            angulos.append(
                motor.Angulo(
                    quadros=_quadros(self._armazenamento, pose),
                    video_id=fonte["video_id"],
                    analise_id=fonte["analise_id"],
                    numero=numero,
                    fps_declarado=float(video.fps),
                    video_sha256=video.sha256,
                    deslocamento_ms=float(fonte["deslocamento_ms"]),
                    inverter_lados=bool(fonte["inverter_lados"]),
                )
            )
        controle = Controle(db, tarefa.id, tentativa, self._agora)
        documento = motor.fundir_luta(angulos, perfis.versao(perfil), controle=controle)
        total = sum(len(angulo.quadros) for angulo in angulos)
        controle.raise_if_cancelled(total)
        substitui = parametros.get("substitui_id")
        analise = Analise(
            id=uuid.uuid4(),
            dojo_id=tarefa.dojo_id,
            sessao_id=sessao.id,
            video_id=None,
            pose_id=None,
            esquema=documento["schema_version"],
            # O modelo da pose, se todos os ângulos usaram o mesmo.
            modelo_sha256=modelos.pop() if len(modelos) == 1 else None,
            perfil_id=perfil.id,
            documento=documento,
            substitui_id=None if substitui is None else uuid.UUID(substitui),
        )
        db.add(analise)
        db.flush()
        # Sem eventos nem avaliações nesta etapa (F6): a revisão continua nas análises de cada ângulo.
        self._concluir(db, tarefa.id, tentativa, analise_id=analise.id, progresso=total)
        auditoria.registrar(
            db, "analise.concluida", ator_id=None, alvo_tipo="analise", alvo_id=analise.id, dojo_id=tarefa.dojo_id
        )
        db.commit()
        _registrar(evento="tarefa", tarefa_id=tarefa.id, situacao="concluida")

    def _analisar(self, db: Session, tarefa: Tarefa, tentativa: int) -> None:
        parametros = tarefa.parametros
        if parametros.get("fundida"):
            self._fundir(db, tarefa, tentativa)
            return
        pose = db.get(PoseRef, uuid.UUID(parametros["pose_id"]))
        if pose is None:
            raise ErroAnalise("keypoints-indisponiveis")
        sessao = db.get_one(SessaoAnalise, pose.sessao_id)
        video = None if pose.video_id is None else db.get_one(Video, pose.video_id)
        fps_declarado = None if video is None else float(video.fps)
        video_sha256 = None if video is None else video.sha256

        quadros = _quadros(self._armazenamento, pose)
        controle = Controle(db, tarefa.id, tentativa, self._agora)
        perfil: PerfilRegraVersao | None = None
        if sessao.tipo == "luta":
            perfil = db.get_one(PerfilRegraVersao, uuid.UUID(parametros["perfil_id"]))
            documento = motor.analisar_luta(
                quadros,
                perfis.versao(perfil),
                fps_declarado=fps_declarado,
                video_sha256=video_sha256,
                controle=controle,
                inverter_lados=bool(parametros.get("inverter_lados")),
            )
        else:
            trechos = parametros.get("trechos_ms")
            documento = motor.analisar_treino(
                quadros,
                fps_declarado=fps_declarado,
                video_sha256=video_sha256,
                modalidade=parametros.get("modalidade"),
                trechos_ms=None if trechos is None else [tuple(t) for t in trechos],
                controle=controle,
            )
        controle.raise_if_cancelled(len(quadros))

        analise = Analise(
            id=uuid.uuid4(),
            dojo_id=tarefa.dojo_id,
            sessao_id=sessao.id,
            video_id=pose.video_id,
            pose_id=pose.id,
            esquema=documento["schema_version"],
            modelo_sha256=pose.modelo_sha256,
            perfil_id=None if perfil is None else perfil.id,
            documento=documento,
            # A correção de Aka e Shiro aponta a análise que corrige (F07-06a, #150).
            substitui_id=None if parametros.get("substitui_id") is None else uuid.UUID(parametros["substitui_id"]),
        )
        db.add(analise)
        db.flush()
        if perfil is not None:
            # Sem relationship entre os modelos, a ordem dos INSERTs é a destes flushes: eventos, depois avaliações.
            linhas = _eventos(documento, analise, perfil.id)
            db.add_all([linha for linha in linhas if isinstance(linha, Evento)])
            db.flush()
            db.add_all([linha for linha in linhas if isinstance(linha, Avaliacao)])
        self._concluir(db, tarefa.id, tentativa, analise_id=analise.id, progresso=len(quadros))
        auditoria.registrar(
            db, "analise.concluida", ator_id=None, alvo_tipo="analise", alvo_id=analise.id, dojo_id=tarefa.dojo_id
        )
        db.commit()
        _registrar(evento="tarefa", tarefa_id=tarefa.id, situacao="concluida")

    def _encerrar(
        self,
        db: Session,
        reserva: Reserva,
        tentativa: int,
        situacao: str,
        erro: str | None,
        acao: str,
        excecao: str | None = None,
    ) -> None:
        alterou = db.execute(
            update(Tarefa)
            .where(Tarefa.id == reserva.tarefa_id, Tarefa.situacao == "executando", Tarefa.tentativas == tentativa)
            .values(situacao=situacao, erro=erro, reservada_ate=None, concluida_em=self._agora())
            .returning(Tarefa.id)
        ).first()
        if alterou is not None:
            auditoria.registrar(
                db, acao, ator_id=None, alvo_tipo="tarefa", alvo_id=reserva.tarefa_id, dojo_id=reserva.dojo_id
            )
        db.commit()
        _registrar(evento="tarefa", tarefa_id=reserva.tarefa_id, situacao=situacao, erro=erro, excecao=excecao)

    def _repetir(self, db: Session, reserva: Reserva, tentativa: int, excecao: str, tipo: str) -> None:
        """Falha passageira: volta à fila com espera, ou falha de vez depois da última tentativa."""
        tarefa = db.get_one(Tarefa, reserva.tarefa_id)
        if tarefa.situacao != "executando" or tarefa.tentativas != tentativa:
            db.rollback()
            return
        if tentativa >= tarefa.max_tentativas:
            self._encerrar(db, reserva, tentativa, "falhou", "tentativas-esgotadas", f"{tipo}.falhou", excecao)
            return
        tarefa.situacao = "pendente"
        tarefa.reservada_ate = None
        tarefa.disponivel_em = self._agora() + espera(tentativa)
        db.commit()
        _registrar(evento="tarefa", tarefa_id=reserva.tarefa_id, situacao="pendente", excecao=excecao)
