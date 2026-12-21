"""Consentimentos pessoais, fora de dojo (SenpAI Mobile A2, Senpai_Mobile_Android#2; ADR 0012).

Mesmas regras dos consentimentos por dojo (T6): conceder de novo na mesma versão devolve o vigente; numa versão nova,
revoga o vigente e cria outro; revogar vale para os pedidos seguintes. O menor não concede nem revoga (T7): o fluxo do
responsável para as finalidades pessoais fica para depois (A2b). Exige o usuário declarado no RLS.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from senpai_backend import auditoria
from senpai_backend.identidade.servico import idade
from senpai_backend.models.dominio import Consentimento, Usuario
from senpai_backend.privacidade import termos
from senpai_backend.privacidade.erros import ErroPrivacidade


def vigente_pessoal(db: Session, titular_id: uuid.UUID, finalidade: str) -> Consentimento | None:
    """O consentimento pessoal não revogado, travado até o fim da transação."""
    return db.scalars(
        select(Consentimento)
        .where(
            Consentimento.titular_id == titular_id,
            Consentimento.dojo_id.is_(None),
            Consentimento.finalidade == finalidade,
            Consentimento.revogado_em.is_(None),
        )
        .with_for_update()
    ).one_or_none()


def menor_de_idade(db: Session, usuario_id: uuid.UUID, idade_minima: int, hoje: datetime) -> bool:
    usuario = db.get_one(Usuario, usuario_id)
    return idade(usuario.data_nascimento, hoje.date()) < idade_minima


class ConsentimentosPessoais:
    def __init__(self, db: Session, usuario_id: uuid.UUID, idade_minima: int, agora: Callable[[], datetime]) -> None:
        self._db = db
        self._eu = usuario_id
        self._idade_minima = idade_minima
        self._agora = agora

    def _auditar(self, acao: str, consentimento_id: uuid.UUID) -> None:
        auditoria.registrar(self._db, acao, ator_id=self._eu, alvo_tipo="consentimento", alvo_id=consentimento_id)

    def _adulto(self) -> None:
        if menor_de_idade(self._db, self._eu, self._idade_minima, self._agora()):
            raise ErroPrivacidade("consentimento-do-responsavel")

    def listar(self) -> list[Consentimento]:
        """Os próprios, vigentes e revogados."""
        return list(
            self._db.scalars(
                select(Consentimento)
                .where(Consentimento.titular_id == self._eu, Consentimento.dojo_id.is_(None))
                .order_by(Consentimento.concedido_em, Consentimento.id)
            )
        )

    def conceder(self, finalidade: str, versao: str) -> tuple[Consentimento, bool]:
        """Devolve o consentimento e se ele é novo."""
        self._adulto()
        if versao != termos.vigente(finalidade, "titular").versao:
            raise ErroPrivacidade("termo-desatualizado")
        anterior = vigente_pessoal(self._db, self._eu, finalidade)
        if anterior is not None and anterior.versao_termo == versao:
            return anterior, False
        agora = self._agora()
        if anterior is not None:
            anterior.revogado_em = agora
            self._db.flush()
            self._auditar("consentimento.revogado", anterior.id)
        novo = Consentimento(
            id=uuid.uuid4(),
            dojo_id=None,
            titular_id=self._eu,
            finalidade=finalidade,
            responsavel_id=None,
            versao_termo=versao,
            concedido_em=agora,
        )
        try:
            with self._db.begin_nested():
                self._db.add(novo)
        except IntegrityError:
            # Outra requisição concedeu a mesma finalidade ao mesmo tempo.
            raise ErroPrivacidade("consentimento-conflito") from None
        self._auditar("consentimento.concedido", novo.id)
        return novo, True

    def revogar(self, consentimento_id: uuid.UUID) -> None:
        self._adulto()
        consentimento = self._db.get(Consentimento, consentimento_id, with_for_update=True)
        # O RLS já esconde os de outras pessoas e os de dojo sem dojo declarado; a conferência fica explícita.
        if consentimento is None or consentimento.dojo_id is not None or consentimento.titular_id != self._eu:
            self._auditar("acesso.negado", consentimento_id)
            self._db.commit()
            raise ErroPrivacidade("nao-encontrado")
        if consentimento.revogado_em is not None:
            raise ErroPrivacidade("consentimento-encerrado")
        consentimento.revogado_em = self._agora()
        self._auditar("consentimento.revogado", consentimento.id)
