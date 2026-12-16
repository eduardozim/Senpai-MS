"""Exportação dos dados do titular (F06-07c2, #118; decisão T8).

- **Pedido:** a própria pessoa, ou o responsável pelo menor. Vira uma tarefa da fila, da conta (sem dojo), e uma linha
  em `exportacao`. Uma exportação aberta por titular e solicitante; outra responde `exportacao-em-andamento`.
- **Arquivo:** o trabalhador monta um ZIP com JSON (e, se pedido, os vídeos e os keypoints) e o grava cifrado. Ele
  vale 7 dias; a limpeza (`objetos limpar`) apaga o vencido.
- **Download:** URL temporária de 5 minutos, como a dos vídeos, servida como anexo.
- **Auditoria:** só IDs e ação.
"""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from senpai_backend import auditoria
from senpai_backend.armazenamento.local import contexto_exportacao
from senpai_backend.armazenamento.urls import Permissao, Urls
from senpai_backend.dojos.servico import Dojos
from senpai_backend.midia.servico import CAMINHO_OBJETOS, UrlTemporaria
from senpai_backend.models.dominio import TASK_FINAL_STATES, Tarefa, Usuario
from senpai_backend.models.identidade import Exportacao
from senpai_backend.privacidade.erros import ErroPrivacidade
from senpai_backend.privacidade.servico import Privacidade

VALIDADE_ARQUIVO = timedelta(days=7)
VALIDADE_URL = timedelta(minutes=5)
TIPO_ZIP = "application/zip"
LISTA_MAXIMA = 20


@dataclass(frozen=True)
class DetalheExportacao:
    exportacao: Exportacao
    situacao: str
    erro: str | None


class Exportacoes:
    def __init__(
        self,
        db: Session,
        dojos: Dojos,
        privacidade: Privacidade,
        urls: Urls,
        agora: Callable[[], datetime],
    ) -> None:
        self._db = db
        self._eu = dojos.usuario_id
        self._privacidade = privacidade
        self._urls = urls
        self._agora = agora

    def _auditar(self, acao: str, alvo_id: uuid.UUID) -> None:
        auditoria.registrar(self._db, acao, ator_id=self._eu, alvo_tipo="exportacao", alvo_id=alvo_id)

    def _titular(self, menor_id: uuid.UUID | None) -> uuid.UUID:
        return self._eu if menor_id is None else self._privacidade.menor_tutelado(menor_id).id

    def pedir(self, incluir_midia: bool, menor_id: uuid.UUID | None = None) -> DetalheExportacao:
        titular_id = self._titular(menor_id)
        # Trava o titular: dois pedidos ao mesmo tempo não criam duas exportações.
        self._db.get_one(Usuario, titular_id, with_for_update=True)
        abertas = self._db.scalar(
            select(func.count())
            .select_from(Exportacao)
            .join(Tarefa, Tarefa.id == Exportacao.tarefa_id)
            .where(
                Exportacao.titular_id == titular_id,
                Exportacao.solicitante_id == self._eu,
                Tarefa.situacao.not_in(TASK_FINAL_STATES),
            )
        )
        if abertas:
            raise ErroPrivacidade("exportacao-em-andamento")
        agora = self._agora()
        exportacao_id = uuid.uuid4()
        chave = f"exportacao:{exportacao_id}"
        tarefa = Tarefa(
            id=uuid.uuid4(),
            dojo_id=None,
            solicitante_id=self._eu,
            titular_id=titular_id,
            tipo="exportacao",
            situacao="pendente",
            chave_idempotencia=chave,
            pedido_sha256=hashlib.sha256(chave.encode()).hexdigest(),
            parametros={"exportacao_id": str(exportacao_id), "incluir_midia": incluir_midia},
            tentativas=0,
            max_tentativas=3,
            disponivel_em=agora,
            progresso=0,
            criada_em=agora,
        )
        self._db.add(tarefa)
        self._db.flush()
        exportacao = Exportacao(
            id=exportacao_id,
            titular_id=titular_id,
            solicitante_id=self._eu,
            tarefa_id=tarefa.id,
            incluir_midia=incluir_midia,
            criada_em=agora,
        )
        self._db.add(exportacao)
        self._db.flush()
        self._auditar("privacidade.exportacao_solicitada", exportacao.id)
        return DetalheExportacao(exportacao, tarefa.situacao, None)

    def listar(self, menor_id: uuid.UUID | None = None) -> list[DetalheExportacao]:
        """As últimas exportações pedidas pela pessoa para o titular, da mais nova para a mais antiga."""
        titular_id = self._titular(menor_id)
        linhas = self._db.execute(
            select(Exportacao, Tarefa.situacao, Tarefa.erro)
            .join(Tarefa, Tarefa.id == Exportacao.tarefa_id)
            .where(Exportacao.titular_id == titular_id, Exportacao.solicitante_id == self._eu)
            .order_by(Exportacao.criada_em.desc(), Exportacao.id)
            .limit(LISTA_MAXIMA)
        ).all()
        return [DetalheExportacao(e, situacao, erro) for e, situacao, erro in linhas]

    def url(self, exportacao_id: uuid.UUID, menor_id: uuid.UUID | None = None) -> UrlTemporaria:
        titular_id = self._titular(menor_id)
        exportacao = self._db.get(Exportacao, exportacao_id)
        if exportacao is None or exportacao.titular_id != titular_id or exportacao.solicitante_id != self._eu:
            raise ErroPrivacidade("nao-encontrado")
        agora = self._agora()
        if exportacao.storage_ref is None or exportacao.expira_em is None or exportacao.expira_em <= agora:
            raise ErroPrivacidade("exportacao-indisponivel")
        permissao = Permissao(
            operacao="ler",
            chave=exportacao.storage_ref,
            contexto=contexto_exportacao(exportacao.id).decode(),
            expira=int((agora + VALIDADE_URL).timestamp()),
            tipo_midia=TIPO_ZIP,
        )
        self._auditar("privacidade.exportacao_baixada", exportacao.id)
        expira = datetime.fromtimestamp(permissao.expira, agora.tzinfo)
        return UrlTemporaria(f"{CAMINHO_OBJETOS}/{self._urls.emitir(permissao)}", "GET", expira)
