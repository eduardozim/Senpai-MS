"""Tarefas de IA da preparação física (A3, Senpai_Mobile_Android#3; ADR 0013).

- **Fila:** a mesma das análises, com os tipos `ia-ficha` e `ia-leitura`, da conta (sem dojo, `titular_id` = quem
  pediu). No máximo 3 tarefas de IA abertas por pessoa (`fila-cheia`); as análises de vídeo contam à parte.
- **Idempotência** (S4): a mesma `Idempotency-Key` com o mesmo pedido devolve a mesma tarefa; com outro pedido (ou já
  usada em outra tarefa), `idempotencia-conflito`. O pedido é resumido em SHA-256 sobre o JSON canônico.
- **Antes de enfileirar:** IA ligada no servidor (`ia-indisponivel`), conta adulta e consentimento `preparacao-ia`
  vigente na versão atual do termo. A leitura exige uma foto própria `enviada` e ainda não usada.
- **Teto global** (A4b, Senpai_Mobile_Android#4): no máximo `SENPAI_LLM_LIMITE_GLOBAL_DIA` tarefas de IA criadas no dia
  (UTC), somando todas as pessoas (`app.contar_tarefas_ia`, que atravessa o RLS e devolve só o número). Acima dele,
  `ia-indisponivel`, até a A5 trazer os limites por pessoa. Um pedido repetido (mesma chave) não conta de novo.
- **Resultado:** só o próprio usuário vê a tarefa, o resultado (24 h) e o código da falha. Cancelar uma pendente
  encerra na hora; em execução, o trabalhador para antes de chamar o provedor ou antes de gravar.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, time
from typing import Any

from sqlalchemy import exists, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from senpai_backend import auditoria
from senpai_backend.analises.erros import ErroAnalise
from senpai_backend.models.dominio import IA_TASK_KINDS, TASK_FINAL_STATES, PreparacaoFoto, Tarefa
from senpai_backend.preparacao.consentimento import falta_consentimento
from senpai_backend.preparacao.erros import ErroPreparacao
from senpai_backend.privacidade.pessoal import menor_de_idade

MAX_ABERTAS = 3
MAX_TENTATIVAS = 3
_CONTAR_HOJE = text("SELECT app.contar_tarefas_ia(:desde)")


def resumo(tipo: str, pedido: dict[str, Any]) -> str:
    canonico = json.dumps({"tipo": tipo, "pedido": pedido}, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonico.encode("utf-8")).hexdigest()


class TarefasIa:
    def __init__(
        self,
        db: Session,
        usuario_id: uuid.UUID,
        idade_minima: int,
        provedor: str | None,
        agora: Callable[[], datetime],
        limite_global_dia: int,
    ) -> None:
        self._db = db
        self._eu = usuario_id
        self._idade_minima = idade_minima
        self._provedor = provedor
        self._agora = agora
        self._limite = limite_global_dia

    def _auditar(self, acao: str, tarefa_id: uuid.UUID) -> None:
        auditoria.registrar(self._db, acao, ator_id=self._eu, alvo_tipo="tarefa", alvo_id=tarefa_id)

    def _foto_livre(self, foto_id: uuid.UUID) -> None:
        foto = self._db.get(PreparacaoFoto, foto_id)
        if foto is None or foto.usuario_id != self._eu:
            raise ErroPreparacao("nao-encontrado")
        usada = self._db.scalar(
            select(
                exists().where(
                    Tarefa.solicitante_id == self._eu,
                    Tarefa.tipo == "ia-leitura",
                    Tarefa.parametros["foto_id"].astext == str(foto_id),
                )
            )
        )
        if foto.situacao != "enviada" or usada:
            raise ErroPreparacao("foto-indisponivel")

    def criar(self, tipo: str, pedido: dict[str, Any], chave: str) -> tuple[Tarefa, bool]:
        """A tarefa e se ela é nova (`False`: a mesma chave e o mesmo pedido de antes)."""
        assert tipo in IA_TASK_KINDS
        if self._provedor is None:
            raise ErroPreparacao("ia-indisponivel")
        if menor_de_idade(self._db, self._eu, self._idade_minima, self._agora()):
            raise ErroPreparacao("consentimento-do-responsavel")
        assinatura = resumo(tipo, pedido)
        anterior = self._db.scalars(
            select(Tarefa).where(Tarefa.solicitante_id == self._eu, Tarefa.chave_idempotencia == chave)
        ).first()
        if anterior is not None:
            if anterior.pedido_sha256 != assinatura:
                raise ErroAnalise("idempotencia-conflito")
            return anterior, False
        falta = falta_consentimento(self._db, self._eu)
        if falta is not None:
            raise ErroPreparacao(falta)
        if tipo == "ia-leitura":
            self._foto_livre(uuid.UUID(pedido["foto_id"]))
        abertas = self._db.scalar(
            select(func.count())
            .select_from(Tarefa)
            .where(
                Tarefa.solicitante_id == self._eu,
                Tarefa.tipo.in_(IA_TASK_KINDS),
                Tarefa.situacao.not_in(TASK_FINAL_STATES),
            )
        )
        if (abertas or 0) >= MAX_ABERTAS:
            raise ErroAnalise("fila-cheia")
        agora = self._agora()
        hoje = datetime.combine(agora.astimezone(UTC).date(), time.min, tzinfo=UTC)
        if self._db.scalar(_CONTAR_HOJE, {"desde": hoje}) >= self._limite:
            raise ErroPreparacao("ia-indisponivel")
        tarefa = Tarefa(
            id=uuid.uuid4(),
            dojo_id=None,
            solicitante_id=self._eu,
            titular_id=self._eu,
            tipo=tipo,
            situacao="pendente",
            chave_idempotencia=chave,
            pedido_sha256=assinatura,
            parametros=pedido,
            tentativas=0,
            max_tentativas=MAX_TENTATIVAS,
            disponivel_em=agora,
            progresso=0,
            criada_em=agora,
        )
        try:
            with self._db.begin_nested():
                self._db.add(tarefa)
        except IntegrityError:
            # A chave já foi usada numa tarefa que o RLS esconde (uma análise de dojo) ou chegou junto.
            raise ErroAnalise("idempotencia-conflito") from None
        self._auditar(f"{tipo}.solicitada", tarefa.id)
        return tarefa, True

    def ver(self, tarefa_id: uuid.UUID) -> Tarefa:
        tarefa = self._db.get(Tarefa, tarefa_id)
        if tarefa is None or tarefa.tipo not in IA_TASK_KINDS or tarefa.solicitante_id != self._eu:
            raise ErroPreparacao("nao-encontrado")
        return tarefa

    def cancelar(self, tarefa_id: uuid.UUID) -> Tarefa:
        tarefa = self.ver(tarefa_id)
        if tarefa.situacao in TASK_FINAL_STATES:
            raise ErroAnalise("tarefa-encerrada")
        agora = self._agora()
        if tarefa.situacao == "pendente":
            tarefa.situacao = "cancelada"
            tarefa.concluida_em = agora
            self._auditar(f"{tarefa.tipo}.cancelada", tarefa.id)
        elif tarefa.cancelamento_pedido_em is None:
            tarefa.cancelamento_pedido_em = agora
            self._auditar(f"{tarefa.tipo}.cancelamento_pedido", tarefa.id)
        return tarefa
