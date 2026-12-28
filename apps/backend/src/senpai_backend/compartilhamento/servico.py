"""Casos de uso do compartilhamento e das revisões humanas (F06-07a, #116; decisões T1 a T3).

- **Conceder** (T1): o kendoca escolhe uma pessoa do próprio dojo, pelo e-mail, que tenha vínculo ativo de professor
  ou gestor. Não há "todos os professores". Conceder de novo à mesma pessoa revoga o anterior e cria outro (mudança
  de escopo), para o histórico ficar completo.
- **Revogar:** só o titular; vale na próxima requisição, porque a leitura confere o compartilhamento a cada vez.
- **Revisar** (T3): o professor com o compartilhamento vigente revisa a avaliação de um golpe: `confirma`,
  `discorda` (com o veredito dele) ou `falso_positivo`, com notas opcionais. A revisão é uma linha nova; a avaliação
  original fica como está. Ninguém revisa o próprio golpe.
- **Leitura das revisões:** o titular e quem tem o compartilhamento vigente.
- **Respostas negadas** (Q8): dojo de que a pessoa não participa, ou recurso de outro dojo, `nao-encontrado`; no
  próprio dojo, sem o papel ou sem o compartilhamento, `sem-permissao`. O administrador da plataforma não tem acesso.
- **Auditoria:** só IDs e ação; nunca e-mail nem o texto das notas.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from senpai_backend.compartilhamento import acesso as leitura
from senpai_backend.compartilhamento.erros import ErroCompartilhamento
from senpai_backend.dojos.permissoes import Permissao
from senpai_backend.dojos.servico import TODOS, Acesso, Dojos
from senpai_backend.identidade.servico import normalizar_email
from senpai_backend.models.dominio import (
    Analise,
    Avaliacao,
    Compartilhamento,
    Evento,
    Revisao,
    SessaoAnalise,
    Usuario,
    VinculoDojo,
)

KENDOCA = frozenset({"kendoca"})
PROFESSOR = frozenset({"professor"})


@dataclass(frozen=True)
class Concedido:
    """O compartilhamento e a outra pessoa: o destinatário, para quem concedeu; o titular, para quem recebeu."""

    compartilhamento: Compartilhamento
    pessoa: Usuario


@dataclass(frozen=True)
class RevisaoFeita:
    revisao: Revisao
    evento_id: uuid.UUID
    analise_id: uuid.UUID
    revisor_nome: str


class Compartilhamentos:
    def __init__(self, db: Session, dojos: Dojos, agora: Callable[[], datetime]) -> None:
        self._db = db
        self._dojos = dojos
        self._eu = dojos.usuario_id
        self._agora = agora

    # --- Auxiliares ------------------------------------------------------------------------------------------

    def _abrir(self, dojo_id: uuid.UUID, permitidos: frozenset[str], permissao: Permissao | None = None) -> Acesso:
        return self._dojos.abrir(dojo_id, permitidos, permissao, administrador=False)

    def _papeis(self, dojo_id: uuid.UUID, usuario_id: uuid.UUID) -> frozenset[str]:
        return frozenset(
            self._db.scalars(
                select(VinculoDojo.papel).where(
                    VinculoDojo.usuario_id == usuario_id,
                    VinculoDojo.dojo_id == dojo_id,
                    VinculoDojo.situacao == "ativo",
                )
            )
        )

    def _evento(self, acesso: Acesso, evento_id: uuid.UUID) -> tuple[Evento, SessaoAnalise]:
        evento = self._db.get(Evento, evento_id)
        if evento is None or evento.dojo_id != acesso.dojo.id:
            raise self._dojos.negar("nao-encontrado", acesso.dojo.id, "evento", evento_id)
        analise = self._db.get_one(Analise, evento.analise_id)
        return evento, self._db.get_one(SessaoAnalise, analise.sessao_id)

    def _vigente_proprio(self, dojo_id: uuid.UUID, destinatario_id: uuid.UUID) -> Compartilhamento | None:
        """O compartilhamento não revogado da pessoa com o destinatário, travado até o fim da transação."""
        return self._db.scalars(
            select(Compartilhamento)
            .where(
                Compartilhamento.dojo_id == dojo_id,
                Compartilhamento.titular_id == self._eu,
                Compartilhamento.destinatario_id == destinatario_id,
                Compartilhamento.revogado_em.is_(None),
            )
            .with_for_update()
        ).first()

    # --- Compartilhamentos -----------------------------------------------------------------------------------

    def conceder(self, dojo_id: uuid.UUID, email: str, videos: bool) -> Concedido:
        self._abrir(dojo_id, KENDOCA)
        destinatario = self._db.scalars(select(Usuario).where(Usuario.email == normalizar_email(email))).first()
        if (
            destinatario is None
            or destinatario.id == self._eu
            or destinatario.situacao != "ativa"
            or not self._dojos.papeis_com(self._papeis(dojo_id, destinatario.id) & leitura.LEEM, "ver_analises")
        ):
            # Não diz se o e-mail tem conta: só que não é professor nem gestor ativo deste dojo, com a
            # permissão de ver análises (#281, etapa 4b).
            raise ErroCompartilhamento("destinatario-invalido")
        agora = self._agora()
        anterior = self._vigente_proprio(dojo_id, destinatario.id)
        if anterior is not None:
            anterior.revogado_em = agora
            self._db.flush()
            self._dojos.auditar("compartilhamento.revogado", dojo_id, "compartilhamento", anterior.id)
        novo = Compartilhamento(
            id=uuid.uuid4(),
            dojo_id=dojo_id,
            titular_id=self._eu,
            destinatario_id=destinatario.id,
            videos=videos,
            concedido_em=agora,
        )
        try:
            with self._db.begin_nested():
                self._db.add(novo)
        except IntegrityError:
            # Outra requisição concedeu à mesma pessoa ao mesmo tempo.
            raise ErroCompartilhamento("compartilhamento-conflito") from None
        self._dojos.auditar("compartilhamento.concedido", dojo_id, "compartilhamento", novo.id)
        return Concedido(novo, destinatario)

    def concedidos(self, dojo_id: uuid.UUID) -> list[Concedido]:
        """Os compartilhamentos que a pessoa concedeu, vigentes e revogados, do mais novo para o mais antigo."""
        self._abrir(dojo_id, TODOS)
        linhas = self._db.execute(
            select(Compartilhamento, Usuario)
            .join(Usuario, Usuario.id == Compartilhamento.destinatario_id)
            .where(Compartilhamento.dojo_id == dojo_id, Compartilhamento.titular_id == self._eu)
            .order_by(Compartilhamento.concedido_em.desc(), Compartilhamento.id)
        )
        return [Concedido(c, u) for c, u in linhas]

    def recebidos(self, dojo_id: uuid.UUID) -> list[Concedido]:
        """Os compartilhamentos vigentes recebidos, enquanto o titular for kendoca do dojo."""
        self._abrir(dojo_id, leitura.LEEM, "ver_analises")
        linhas = self._db.execute(
            select(Compartilhamento, Usuario)
            .join(Usuario, Usuario.id == Compartilhamento.titular_id)
            .join(
                VinculoDojo,
                (VinculoDojo.usuario_id == Compartilhamento.titular_id)
                & (VinculoDojo.dojo_id == dojo_id)
                & (VinculoDojo.papel == "kendoca")
                & (VinculoDojo.situacao == "ativo"),
            )
            .where(
                Compartilhamento.dojo_id == dojo_id,
                Compartilhamento.destinatario_id == self._eu,
                Compartilhamento.revogado_em.is_(None),
            )
            .order_by(Usuario.nome, Compartilhamento.id)
        )
        return [Concedido(c, u) for c, u in linhas]

    def revogar(self, dojo_id: uuid.UUID, compartilhamento_id: uuid.UUID) -> Compartilhamento:
        self._abrir(dojo_id, TODOS)
        compartilhamento = self._db.get(Compartilhamento, compartilhamento_id)
        if compartilhamento is None or compartilhamento.dojo_id != dojo_id:
            raise self._dojos.negar("nao-encontrado", dojo_id, "compartilhamento", compartilhamento_id)
        if compartilhamento.titular_id != self._eu:
            raise self._dojos.negar("sem-permissao", dojo_id, "compartilhamento", compartilhamento_id)
        if compartilhamento.revogado_em is not None:
            raise ErroCompartilhamento("compartilhamento-encerrado")
        compartilhamento.revogado_em = self._agora()
        self._dojos.auditar("compartilhamento.revogado", dojo_id, "compartilhamento", compartilhamento_id)
        return compartilhamento

    # --- Revisões --------------------------------------------------------------------------------------------

    def revisar(
        self, dojo_id: uuid.UUID, evento_id: uuid.UUID, decisao: str, veredito: str | None, notas: str | None
    ) -> RevisaoFeita:
        acesso = self._abrir(dojo_id, PROFESSOR, "revisar_golpes")
        evento, sessao = self._evento(acesso, evento_id)
        if sessao.criada_por == self._eu:
            raise self._dojos.negar("sem-permissao", dojo_id, "evento", evento_id)
        leitura.conferir(
            self._db, self._dojos, acesso, sessao.criada_por, "analises", "evento", evento_id, auditar=False
        )
        avaliacao = self._db.scalars(select(Avaliacao).where(Avaliacao.evento_id == evento.id)).first()
        if avaliacao is None:
            raise ErroCompartilhamento("evento-sem-avaliacao")
        if (decisao == "discorda") != (veredito is not None):
            raise ErroCompartilhamento("revisao-invalida")
        revisor = self._db.get_one(Usuario, self._eu)
        revisao = Revisao(
            id=uuid.uuid4(),
            dojo_id=dojo_id,
            avaliacao_id=avaliacao.id,
            revisor_id=self._eu,
            decisao=decisao,
            veredito=veredito,
            graduacao_revisor=revisor.graduacao,
            notas=notas,
            criada_em=self._agora(),
        )
        self._db.add(revisao)
        self._db.flush()
        self._dojos.auditar("revisao.criada", dojo_id, "revisao", revisao.id)
        return RevisaoFeita(revisao, evento.id, evento.analise_id, revisor.nome)

    def revisoes(self, dojo_id: uuid.UUID, evento_id: uuid.UUID) -> list[RevisaoFeita]:
        """As revisões do golpe, da mais antiga para a mais nova: para o titular e quem tem o compartilhamento."""
        acesso = self._abrir(dojo_id, TODOS)
        evento, sessao = self._evento(acesso, evento_id)
        leitura.conferir(self._db, self._dojos, acesso, sessao.criada_por, "analises", "evento", evento_id)
        linhas = self._db.execute(
            select(Revisao, Usuario.nome)
            .join(Avaliacao, Avaliacao.id == Revisao.avaliacao_id)
            .join(Usuario, Usuario.id == Revisao.revisor_id)
            .where(Avaliacao.evento_id == evento.id)
            .order_by(Revisao.criada_em, Revisao.id)
        )
        return [RevisaoFeita(r, evento.id, evento.analise_id, nome) for r, nome in linhas]

    def recebidas(self, dojo_id: uuid.UUID, limite: int, antes: datetime | None) -> list[RevisaoFeita]:
        """As revisões dos próprios golpes, da mais nova para a mais antiga."""
        self._abrir(dojo_id, TODOS)
        consulta = (
            select(Revisao, Evento.id, Evento.analise_id, Usuario.nome)
            .join(Avaliacao, Avaliacao.id == Revisao.avaliacao_id)
            .join(Evento, Evento.id == Avaliacao.evento_id)
            .join(Analise, Analise.id == Evento.analise_id)
            .join(SessaoAnalise, SessaoAnalise.id == Analise.sessao_id)
            .join(Usuario, Usuario.id == Revisao.revisor_id)
            .where(Revisao.dojo_id == dojo_id, SessaoAnalise.criada_por == self._eu)
        )
        if antes is not None:
            consulta = consulta.where(Revisao.criada_em < antes)
        consulta = consulta.order_by(Revisao.criada_em.desc(), Revisao.id).limit(limite)
        return [RevisaoFeita(r, e, a, nome) for r, e, a, nome in self._db.execute(consulta)]
