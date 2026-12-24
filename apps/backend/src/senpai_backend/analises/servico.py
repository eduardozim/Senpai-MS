"""Casos de uso de sessões, análises, tarefas e histórico (F06-06, #114; decisões S3 a S5, S8 a S10).

- **Permissões** (S9 e ponto 3): só o kendoca pede análise, e cada um vê só as próprias sessões, tarefas, análises,
  eventos e histórico. Professor e gestor leem sessões, análises, eventos e histórico de um kendoca só com o
  compartilhamento vigente (F06-07a, #116; T2), sem pedir nem cancelar. O administrador da plataforma não tem acesso.
- **Respostas negadas** (Q8): dojo de que a pessoa não participa, ou recurso de outro dojo, responde
  `nao-encontrado`; no próprio dojo, recurso de outra pessoa ou sem o papel, `sem-permissao`. Toda negação gera
  `acesso.negado` na auditoria.
- **Idempotência** (S4): a mesma `Idempotency-Key` com o mesmo pedido devolve a mesma tarefa; com outro pedido,
  `idempotencia-conflito`. O pedido é resumido em SHA-256, sobre o JSON canônico dos parâmetros.
- **Fila** (S3): no máximo 3 tarefas abertas (pendentes ou executando) por pessoa; acima disso, `fila-cheia`.
- **Cancelamento** (S5): tarefa pendente é cancelada na hora; em execução, o trabalhador para no próximo lote.
- **Correção de Aka e Shiro** (F07-06a, #150; EE3): o titular pede uma análise nova da mesma luta, com os mesmos
  keypoints e a mesma versão do perfil, e os dois lados trocados logo depois do rastreamento. A original fica como
  está; a nova aponta para ela (`substitui_id`, o reprocessamento sem sobrescrita da F05). Corrigir de novo desfaz a
  troca. A troca fica nos parâmetros da tarefa (`inverter_lados`); não há migração.
- **Análise fundida** (F08-05a, #219; F2, F3 e F7): o titular pede a fusão dos ângulos da luta; exige 2 ou mais vídeos
  com análise vigente (A3: a mais recente que nenhuma correção substituiu). A tarefa guarda, no pedido, a análise, a
  pose, o deslocamento e a troca de lados de cada vídeo; pedir de novo cria uma análise nova que aponta a fundida
  anterior. O histórico lista a análise fundida, e no painel ela representa a luta de vários ângulos (F08-05b, #221; R4).
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from senpai_ai_engine.training import MODALITIES
from sqlalchemy import func, or_, select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from senpai_backend.analises import perfis
from senpai_backend.analises.erros import ErroAnalise
from senpai_backend.compartilhamento import acesso as leitura
from senpai_backend.dojos.servico import TODOS, Acesso, Dojos
from senpai_backend.models.dominio import (
    FUSED_MATCH_SCHEMA,
    TASK_FINAL_STATES,
    Analise,
    Avaliacao,
    Evento,
    PerfilRegraVersao,
    PoseRef,
    SessaoAnalise,
    Tarefa,
    Video,
)

KENDOCA = frozenset({"kendoca"})
MAX_ABERTAS = 3
MAX_TENTATIVAS = 3
LIMITE_PADRAO = 50
LIMITE_MAXIMO = 100
# Luta é a análise de um ângulo e a fundida (F08-05b, R4); treino é só a de treino.
ESQUEMAS_POR_TIPO = {"luta": ("match-analysis.v1", FUSED_MATCH_SCHEMA), "treino": ("training-analysis.v1",)}


@dataclass(frozen=True)
class Pedido:
    pose_id: uuid.UUID
    perfil: str | None = None
    modalidade: str | None = None
    trechos_ms: Sequence[tuple[float, float, str]] | None = None


@dataclass(frozen=True)
class EventoAvaliado:
    evento: Evento
    avaliacao: Avaliacao | None


@dataclass(frozen=True)
class DetalheAnalise:
    analise: Analise
    perfil: PerfilRegraVersao | None
    lados_invertidos: bool = False
    # O lado do kendoca na luta, da sessão (#194); só o histórico o preenche.
    lado: str | None = None


def resumo_pedido(sessao_id: uuid.UUID, pedido: Pedido) -> str:
    canonico = {
        "sessao_id": str(sessao_id),
        "pose_id": str(pedido.pose_id),
        "perfil": pedido.perfil,
        "modalidade": pedido.modalidade,
        "trechos_ms": None if pedido.trechos_ms is None else [list(t) for t in pedido.trechos_ms],
    }
    return _resumo(canonico)


def resumo_fusao(sessao_id: uuid.UUID, perfil: str | None) -> str:
    return _resumo({"fusao": str(sessao_id), "perfil": perfil})


def resumo_correcao(analise_id: uuid.UUID) -> str:
    return _resumo({"correcao": "inverter_aka_shiro", "analise_id": str(analise_id)})


def _resumo(canonico: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(canonico, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class Analises:
    def __init__(self, db: Session, dojos: Dojos, agora: Callable[[], datetime]) -> None:
        self._db = db
        self._dojos = dojos
        self._eu = dojos.usuario_id
        self._agora = agora

    # --- Auxiliares ------------------------------------------------------------------------------------------

    def _abrir(self, dojo_id: uuid.UUID, permitidos: frozenset[str]) -> Acesso:
        return self._dojos.abrir(dojo_id, permitidos, administrador=False)

    def _sessao(self, acesso: Acesso, sessao_id: uuid.UUID) -> SessaoAnalise:
        sessao = self._db.get(SessaoAnalise, sessao_id)
        if sessao is None or sessao.dojo_id != acesso.dojo.id:
            raise self._dojos.negar("nao-encontrado", acesso.dojo.id, "sessao", sessao_id)
        if sessao.criada_por != self._eu:
            raise self._dojos.negar("sem-permissao", acesso.dojo.id, "sessao", sessao_id)
        return sessao

    def _tarefa(self, acesso: Acesso, tarefa_id: uuid.UUID) -> Tarefa:
        tarefa = self._db.get(Tarefa, tarefa_id)
        if tarefa is None or tarefa.dojo_id != acesso.dojo.id:
            raise self._dojos.negar("nao-encontrado", acesso.dojo.id, "tarefa", tarefa_id)
        if tarefa.solicitante_id != self._eu:
            raise self._dojos.negar("sem-permissao", acesso.dojo.id, "tarefa", tarefa_id)
        return tarefa

    def _analise(self, acesso: Acesso, analise_id: uuid.UUID) -> Analise:
        analise = self._db.get(Analise, analise_id)
        if analise is None or analise.dojo_id != acesso.dojo.id:
            raise self._dojos.negar("nao-encontrado", acesso.dojo.id, "analise", analise_id)
        sessao = self._db.get_one(SessaoAnalise, analise.sessao_id)
        leitura.conferir(self._db, self._dojos, acesso, sessao.criada_por, "analises", "analise", analise_id)
        return analise

    def _titular(self, dojo_id: uuid.UUID, kendoca_id: uuid.UUID | None) -> uuid.UUID:
        """De quem é a lista: a própria pessoa ou, com o compartilhamento, o kendoca pedido."""
        acesso = self._abrir(dojo_id, TODOS)
        titular = self._eu if kendoca_id is None else kendoca_id
        leitura.conferir(self._db, self._dojos, acesso, titular, "analises", "usuario", titular)
        return titular

    def _parametros(self, sessao: SessaoAnalise, pedido: Pedido) -> dict[str, Any]:
        """Confere o pedido contra o tipo da sessão e resolve o perfil vigente (luta)."""
        parametros: dict[str, Any] = {"sessao_id": str(sessao.id), "pose_id": str(pedido.pose_id)}
        if sessao.tipo == "luta":
            if pedido.modalidade is not None or pedido.trechos_ms is not None:
                raise ErroAnalise("parametros-invalidos")
            perfil = perfis.vigente(self._db, pedido.perfil or perfis.PADRAO)
            if perfil is None:
                raise ErroAnalise("perfil-nao-encontrado")
            return parametros | {"perfil": perfil.nome, "perfil_id": str(perfil.id), "perfil_versao": perfil.versao}
        if pedido.perfil is not None:
            raise ErroAnalise("parametros-invalidos")
        chaves = [pedido.modalidade] + [t[2] for t in pedido.trechos_ms or ()]
        if any(chave is not None and chave not in MODALITIES for chave in chaves):
            raise ErroAnalise("parametros-invalidos")
        if pedido.trechos_ms is not None and any(not 0 <= a < b for a, b, _ in pedido.trechos_ms):
            raise ErroAnalise("parametros-invalidos")
        trechos = None if pedido.trechos_ms is None else [list(t) for t in pedido.trechos_ms]
        return parametros | {"modalidade": pedido.modalidade, "trechos_ms": trechos}

    # --- Sessões ---------------------------------------------------------------------------------------------

    def listar_sessoes(
        self, dojo_id: uuid.UUID, limite: int, antes: datetime | None, kendoca_id: uuid.UUID | None = None
    ) -> list[SessaoAnalise]:
        """As sessões do titular, da mais nova para a mais antiga; `antes` pagina pela data de criação."""
        titular = self._titular(dojo_id, kendoca_id)
        consulta = select(SessaoAnalise).where(SessaoAnalise.dojo_id == dojo_id, SessaoAnalise.criada_por == titular)
        if antes is not None:
            consulta = consulta.where(SessaoAnalise.criado_em < antes)
        consulta = consulta.order_by(SessaoAnalise.criado_em.desc(), SessaoAnalise.id).limit(limite)
        return list(self._db.scalars(consulta))

    # --- Tarefas ---------------------------------------------------------------------------------------------

    def pedir_analise(
        self, dojo_id: uuid.UUID, sessao_id: uuid.UUID, chave: str, pedido: Pedido
    ) -> tuple[Tarefa, bool]:
        """Devolve a tarefa e se ela foi criada agora (False: repetição do mesmo pedido)."""
        acesso = self._abrir(dojo_id, KENDOCA)
        sessao = self._sessao(acesso, sessao_id)
        resumo = resumo_pedido(sessao.id, pedido)
        anterior = self._repetida(chave, resumo)
        if anterior is not None:
            return anterior, False
        pose = self._db.get(PoseRef, pedido.pose_id)
        if pose is None or pose.dojo_id != dojo_id or pose.sessao_id != sessao.id:
            raise self._dojos.negar("nao-encontrado", dojo_id, "pose", pedido.pose_id)
        parametros = self._parametros(sessao, pedido)
        return self._enfileirar(dojo_id, chave, resumo, parametros, pose.quadros, "analise.solicitada"), True

    def corrigir_lados(self, dojo_id: uuid.UUID, analise_id: uuid.UUID, chave: str) -> tuple[Tarefa, bool]:
        """Pede a análise da mesma luta com Aka e Shiro trocados. Devolve a tarefa e se ela foi criada agora."""
        acesso = self._abrir(dojo_id, KENDOCA)
        analise = self._db.get(Analise, analise_id)
        if analise is None or analise.dojo_id != dojo_id:
            raise self._dojos.negar("nao-encontrado", dojo_id, "analise", analise_id)
        sessao = self._sessao(acesso, analise.sessao_id)
        resumo = resumo_correcao(analise.id)
        anterior = self._repetida(chave, resumo)
        if anterior is not None:
            return anterior, False
        pose = None if analise.pose_id is None else self._db.get(PoseRef, analise.pose_id)
        perfil = None if analise.perfil_id is None else self._db.get(PerfilRegraVersao, analise.perfil_id)
        if sessao.tipo != "luta" or pose is None or perfil is None:
            raise ErroAnalise("correcao-indisponivel")
        parametros = {
            "sessao_id": str(sessao.id),
            "pose_id": str(pose.id),
            "perfil": perfil.nome,
            "perfil_id": str(perfil.id),
            "perfil_versao": perfil.versao,
            "inverter_lados": not self.lados_invertidos(analise),
            "substitui_id": str(analise.id),
        }
        return self._enfileirar(dojo_id, chave, resumo, parametros, pose.quadros, "analise.correcao_solicitada"), True

    def pedir_fusao(
        self, dojo_id: uuid.UUID, sessao_id: uuid.UUID, chave: str, perfil_nome: str | None
    ) -> tuple[Tarefa, bool]:
        """Pede a análise fundida dos ângulos da luta (F2). Devolve a tarefa e se ela foi criada agora."""
        acesso = self._abrir(dojo_id, KENDOCA)
        sessao = self._sessao(acesso, sessao_id)
        resumo = resumo_fusao(sessao.id, perfil_nome)
        anterior = self._repetida(chave, resumo)
        if anterior is not None:
            return anterior, False
        if sessao.tipo != "luta":
            raise ErroAnalise("sessao-nao-e-luta")
        perfil = perfis.vigente(self._db, perfil_nome or perfis.PADRAO)
        if perfil is None:
            raise ErroAnalise("perfil-nao-encontrado")
        vigentes = self._vigentes_por_video(sessao.id)
        if len(vigentes) < 2:
            raise ErroAnalise("angulos-insuficientes")
        fontes = []
        total = 0
        for video, analise, pose in vigentes:
            fontes.append(
                {
                    "video_id": str(video.id),
                    "analise_id": str(analise.id),
                    "pose_id": str(pose.id),
                    "deslocamento_ms": float(video.deslocamento_ms),
                    "inverter_lados": self.lados_invertidos(analise),
                }
            )
            total += pose.quadros
        nova = aliased(Analise)
        fundida_anterior = self._db.scalar(
            select(Analise.id)
            .where(
                Analise.sessao_id == sessao.id,
                Analise.esquema == FUSED_MATCH_SCHEMA,
                ~select(nova.id).where(nova.substitui_id == Analise.id).exists(),
            )
            .order_by(Analise.criada_em.desc(), Analise.id.desc())
            .limit(1)
        )
        parametros = {
            "sessao_id": str(sessao.id),
            "fundida": True,
            "perfil": perfil.nome,
            "perfil_id": str(perfil.id),
            "perfil_versao": perfil.versao,
            "fontes": fontes,
            "substitui_id": None if fundida_anterior is None else str(fundida_anterior),
        }
        return self._enfileirar(dojo_id, chave, resumo, parametros, total, "analise.fusao_solicitada"), True

    def _vigentes_por_video(self, sessao_id: uuid.UUID) -> list[tuple[Video, Analise, PoseRef]]:
        """A análise vigente de cada vídeo da luta (A3), com os keypoints, na ordem dos vídeos na grade."""
        linhas = self._db.execute(
            select(Analise, Video, PoseRef)
            .join(Video, Video.id == Analise.video_id)
            .join(PoseRef, PoseRef.id == Analise.pose_id)
            .where(Analise.sessao_id == sessao_id, Analise.esquema == "match-analysis.v1")
            .order_by(Analise.criada_em, Analise.id)
        ).all()
        substituidas = set(
            self._db.scalars(
                select(Analise.substitui_id).where(Analise.sessao_id == sessao_id, Analise.substitui_id.is_not(None))
            )
        )
        por_video: dict[uuid.UUID, tuple[Video, Analise, PoseRef]] = {}
        for analise, video, pose in linhas:
            if analise.id not in substituidas:
                por_video[video.id] = (video, analise, pose)
        return sorted(por_video.values(), key=lambda item: (item[0].criado_em, item[0].id))

    def lados_invertidos(self, analise: Analise) -> bool:
        """Se a análise saiu com Aka e Shiro trocados, pelos parâmetros da tarefa que a criou."""
        parametros = self._db.scalar(select(Tarefa.parametros).where(Tarefa.analise_id == analise.id))
        return bool(parametros and parametros.get("inverter_lados"))

    def _repetida(self, chave: str, resumo: str) -> Tarefa | None:
        """A tarefa já criada com esta chave, se o pedido for o mesmo; outro pedido com a chave é conflito."""
        anterior = self._db.scalars(
            select(Tarefa).where(Tarefa.solicitante_id == self._eu, Tarefa.chave_idempotencia == chave)
        ).first()
        if anterior is not None and anterior.pedido_sha256 != resumo:
            raise ErroAnalise("idempotencia-conflito")
        return anterior

    def _enfileirar(
        self, dojo_id: uuid.UUID, chave: str, resumo: str, parametros: dict[str, Any], total: int, acao: str
    ) -> Tarefa:
        abertas = self._db.scalar(
            select(func.count())
            .select_from(Tarefa)
            .where(
                Tarefa.solicitante_id == self._eu,
                # Exportação e exclusão da conta não ocupam a fila do kendoca (F06-07c2, #118).
                Tarefa.tipo == "analise",
                Tarefa.situacao.not_in(TASK_FINAL_STATES),
            )
        )
        if (abertas or 0) >= MAX_ABERTAS:
            raise ErroAnalise("fila-cheia")
        tarefa = Tarefa(
            id=uuid.uuid4(),
            dojo_id=dojo_id,
            solicitante_id=self._eu,
            tipo="analise",
            situacao="pendente",
            chave_idempotencia=chave,
            pedido_sha256=resumo,
            parametros=parametros,
            tentativas=0,
            max_tentativas=MAX_TENTATIVAS,
            disponivel_em=self._agora(),
            progresso=0,
            total=total,
            criada_em=self._agora(),
        )
        try:
            with self._db.begin_nested():
                self._db.add(tarefa)
        except IntegrityError:
            # A mesma chave já foi usada noutro dojo (que o RLS esconde) ou chegou junto, noutra requisição.
            raise ErroAnalise("idempotencia-conflito") from None
        self._dojos.auditar(acao, dojo_id, "tarefa", tarefa.id)
        return tarefa

    def ver_tarefa(self, dojo_id: uuid.UUID, tarefa_id: uuid.UUID) -> Tarefa:
        return self._tarefa(self._abrir(dojo_id, TODOS), tarefa_id)

    def cancelar(self, dojo_id: uuid.UUID, tarefa_id: uuid.UUID) -> Tarefa:
        tarefa = self._tarefa(self._abrir(dojo_id, TODOS), tarefa_id)
        if tarefa.situacao in TASK_FINAL_STATES:
            raise ErroAnalise("tarefa-encerrada")
        agora = self._agora()
        if tarefa.situacao == "pendente":
            tarefa.situacao = "cancelada"
            tarefa.concluida_em = agora
            self._dojos.auditar("analise.cancelada", dojo_id, "tarefa", tarefa.id)
        elif tarefa.cancelamento_pedido_em is None:
            tarefa.cancelamento_pedido_em = agora
            self._dojos.auditar("analise.cancelamento_pedido", dojo_id, "tarefa", tarefa.id)
        return tarefa

    # --- Análises --------------------------------------------------------------------------------------------

    def ver_analise(self, dojo_id: uuid.UUID, analise_id: uuid.UUID) -> DetalheAnalise:
        analise = self._analise(self._abrir(dojo_id, TODOS), analise_id)
        perfil = None if analise.perfil_id is None else self._db.get(PerfilRegraVersao, analise.perfil_id)
        return DetalheAnalise(analise, perfil, self.lados_invertidos(analise))

    def eventos(self, dojo_id: uuid.UUID, analise_id: uuid.UUID) -> list[EventoAvaliado]:
        analise = self._analise(self._abrir(dojo_id, TODOS), analise_id)
        linhas = self._db.execute(
            select(Evento, Avaliacao)
            .outerjoin(Avaliacao, Avaliacao.evento_id == Evento.id)
            .where(Evento.analise_id == analise.id)
            .order_by(Evento.quadro, Evento.tipo, Evento.id)
        )
        return [EventoAvaliado(evento, avaliacao) for evento, avaliacao in linhas]

    def historico(
        self,
        dojo_id: uuid.UUID,
        limite: int,
        antes: datetime | None,
        kendoca_id: uuid.UUID | None = None,
        *,
        antes_id: uuid.UUID | None = None,
        esquema: str | None = None,
        tipo: str | None = None,
        desde: datetime | None = None,
        ate: datetime | None = None,
        sem_substituidas: bool = False,
    ) -> list[DetalheAnalise]:
        """As análises do titular, da mais nova para a mais antiga (F07-07a, #154; FF2).

        `esquema` escolhe um esquema; `tipo` escolhe luta (a de um ângulo e a fundida) ou treino; `desde` (inclusive) e `ate` (exclusive) filtram o período. `antes` e
        `antes_id` paginam pelo último item da página anterior: análises do mesmo instante são desempatadas pelo ID.
        Só com `antes`, vale o corte antigo, que pode pular análises do mesmo instante. `sem_substituidas` deixa de
        fora a análise que uma correção substituiu, para a mesma luta não contar duas vezes (#194). Pelo mesmo motivo,
        deixa de fora as análises de cada ângulo de uma sessão com análises de 2 ou mais vídeos diferentes (F08-03, #211;
        D3 revista em #213): cada câmera vê os mesmos golpes, e a luta conta uma vez, pela análise fundida vigente
        (F08-05b, #221, R4); sem fundida, fica fora. O ângulo sem análise (EE11) não conta, e a correção de Aka e Shiro
        repete o vídeo da original.
        """
        titular = self._titular(dojo_id, kendoca_id)
        consulta = (
            select(Analise, PerfilRegraVersao, SessaoAnalise.lado)
            .join(SessaoAnalise, SessaoAnalise.id == Analise.sessao_id)
            .outerjoin(PerfilRegraVersao, PerfilRegraVersao.id == Analise.perfil_id)
            .where(Analise.dojo_id == dojo_id, SessaoAnalise.criada_por == titular)
        )
        if esquema is not None:
            consulta = consulta.where(Analise.esquema == esquema)
        if tipo is not None:
            consulta = consulta.where(Analise.esquema.in_(ESQUEMAS_POR_TIPO[tipo]))
        if sem_substituidas:
            nova = aliased(Analise)
            consulta = consulta.where(~select(nova.id).where(nova.substitui_id == Analise.id).exists())
            outra = aliased(Analise)
            cameras = (
                select(func.count(func.distinct(outra.video_id)))
                .where(outra.sessao_id == Analise.sessao_id)
                .scalar_subquery()
            )
            consulta = consulta.where(or_(Analise.esquema == FUSED_MATCH_SCHEMA, cameras < 2))
        if desde is not None:
            consulta = consulta.where(Analise.criada_em >= desde)
        if ate is not None:
            consulta = consulta.where(Analise.criada_em < ate)
        if antes is not None and antes_id is not None:
            consulta = consulta.where(tuple_(Analise.criada_em, Analise.id) < tuple_(antes, antes_id))
        elif antes is not None:
            consulta = consulta.where(Analise.criada_em < antes)
        consulta = consulta.order_by(Analise.criada_em.desc(), Analise.id.desc()).limit(limite)
        return [DetalheAnalise(analise, perfil, lado=lado) for analise, perfil, lado in self._db.execute(consulta)]
