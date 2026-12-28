"""Casos de uso do ensino (F06-07b, #117; decisão T5).

- **Atividade:** do dojo. Professor e gestor criam; todo membro ativo vê. Cancela quem criou, ou um gestor.
- **Meta:** por aluno. Só o professor com o compartilhamento vigente do aluno cria (T1). Só a situação muda, pelo
  professor que criou e enquanto o compartilhamento valer: de `aberta` para `concluida` ou `cancelada`.
- **Parecer:** `avaliacao` ou `feedback` em texto, do professor com o compartilhamento vigente. Imutável: corrigir é
  escrever outro. Pode apontar uma sessão ou uma análise do próprio aluno.
- **Leitura de metas e pareceres:** o aluno e quem tem o compartilhamento vigente (as leituras deste geram
  `compartilhamento.lido`).
- **Respostas negadas** (Q8): dojo de que a pessoa não participa, ou recurso de outro dojo, `nao-encontrado`; no
  próprio dojo, sem o papel ou sem o compartilhamento, `sem-permissao`. O administrador da plataforma não tem acesso.
- **Permissões do perfil** (#281, etapa 4b): criar atividades e escrever metas e pareceres podem estar desligadas. Cancelar
  a atividade já criada continua valendo.
- **Auditoria:** só IDs e ação; nunca títulos nem textos.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from senpai_backend.compartilhamento import acesso as leitura
from senpai_backend.dojos.permissoes import Permissao
from senpai_backend.dojos.servico import TODOS, Acesso, Dojos
from senpai_backend.ensino.erros import ErroEnsino
from senpai_backend.models.dominio import Analise, Atividade, Meta, Parecer, SessaoAnalise, Usuario

CRIAM_ATIVIDADE = frozenset({"gestor", "professor"})
PROFESSOR = frozenset({"professor"})


@dataclass(frozen=True)
class ComAutor:
    """O registro e o nome de quem o criou."""

    registro: Atividade | Meta | Parecer
    autor_nome: str


class Ensino:
    def __init__(self, db: Session, dojos: Dojos, agora: Callable[[], datetime]) -> None:
        self._db = db
        self._dojos = dojos
        self._eu = dojos.usuario_id
        self._agora = agora

    # --- Auxiliares ------------------------------------------------------------------------------------------

    def _abrir(self, dojo_id: uuid.UUID, permitidos: frozenset[str], permissao: Permissao | None = None) -> Acesso:
        return self._dojos.abrir(dojo_id, permitidos, permissao, administrador=False)

    def _nome(self, usuario_id: uuid.UUID) -> str:
        return self._db.get_one(Usuario, usuario_id).nome

    def _aluno(self, acesso: Acesso, kendoca_id: uuid.UUID, alvo_tipo: str) -> None:
        """O professor escreve só para outro aluno, que lhe concedeu o compartilhamento vigente."""
        if kendoca_id == self._eu:
            raise self._dojos.negar("sem-permissao", acesso.dojo.id, alvo_tipo, None)
        leitura.conferir(self._db, self._dojos, acesso, kendoca_id, "analises", "usuario", kendoca_id, auditar=False)

    def _titular(self, dojo_id: uuid.UUID, kendoca_id: uuid.UUID | None) -> uuid.UUID:
        acesso = self._abrir(dojo_id, TODOS)
        titular = self._eu if kendoca_id is None else kendoca_id
        leitura.conferir(self._db, self._dojos, acesso, titular, "analises", "usuario", titular)
        return titular

    def _conferir_ligacao(
        self, dojo_id: uuid.UUID, kendoca_id: uuid.UUID, sessao_id: uuid.UUID | None, analise_id: uuid.UUID | None
    ) -> None:
        """A sessão ou a análise apontada tem de ser do aluno, neste dojo; a recusa não diz de quem é."""
        if sessao_id is not None and analise_id is not None:
            raise ErroEnsino("ligacao-invalida")
        if analise_id is not None:
            analise = self._db.get(Analise, analise_id)
            sessao_id = None if analise is None else analise.sessao_id
            if sessao_id is None:
                raise ErroEnsino("ligacao-invalida")
        if sessao_id is not None:
            sessao = self._db.get(SessaoAnalise, sessao_id)
            if sessao is None or sessao.dojo_id != dojo_id or sessao.criada_por != kendoca_id:
                raise ErroEnsino("ligacao-invalida")

    # --- Atividades ------------------------------------------------------------------------------------------

    def criar_atividade(self, dojo_id: uuid.UUID, titulo: str, descricao: str | None, data: date | None) -> ComAutor:
        self._abrir(dojo_id, CRIAM_ATIVIDADE, "criar_atividades")
        atividade = Atividade(
            id=uuid.uuid4(),
            dojo_id=dojo_id,
            criada_por=self._eu,
            titulo=titulo,
            descricao=descricao,
            data=data,
            criada_em=self._agora(),
        )
        self._db.add(atividade)
        self._db.flush()
        self._dojos.auditar("atividade.criada", dojo_id, "atividade", atividade.id)
        return ComAutor(atividade, self._nome(self._eu))

    def atividades(self, dojo_id: uuid.UUID, limite: int, antes: datetime | None) -> list[ComAutor]:
        """As atividades do dojo, canceladas inclusive, da mais nova para a mais antiga."""
        self._abrir(dojo_id, TODOS)
        consulta = (
            select(Atividade, Usuario.nome)
            .join(Usuario, Usuario.id == Atividade.criada_por)
            .where(Atividade.dojo_id == dojo_id)
        )
        if antes is not None:
            consulta = consulta.where(Atividade.criada_em < antes)
        consulta = consulta.order_by(Atividade.criada_em.desc(), Atividade.id).limit(limite)
        return [ComAutor(a, nome) for a, nome in self._db.execute(consulta)]

    def cancelar_atividade(self, dojo_id: uuid.UUID, atividade_id: uuid.UUID) -> None:
        acesso = self._abrir(dojo_id, CRIAM_ATIVIDADE)
        atividade = self._db.get(Atividade, atividade_id)
        if atividade is None or atividade.dojo_id != dojo_id:
            raise self._dojos.negar("nao-encontrado", dojo_id, "atividade", atividade_id)
        if atividade.criada_por != self._eu and "gestor" not in acesso.papeis:
            raise self._dojos.negar("sem-permissao", dojo_id, "atividade", atividade_id)
        if atividade.cancelada_em is not None:
            raise ErroEnsino("atividade-cancelada")
        atividade.cancelada_em = self._agora()
        self._dojos.auditar("atividade.cancelada", dojo_id, "atividade", atividade_id)

    # --- Metas -----------------------------------------------------------------------------------------------

    def criar_meta(
        self, dojo_id: uuid.UUID, kendoca_id: uuid.UUID, titulo: str, descricao: str | None, prazo: date | None
    ) -> ComAutor:
        self._aluno(self._abrir(dojo_id, PROFESSOR, "escrever_metas"), kendoca_id, "meta")
        meta = Meta(
            id=uuid.uuid4(),
            dojo_id=dojo_id,
            kendoca_id=kendoca_id,
            professor_id=self._eu,
            titulo=titulo,
            descricao=descricao,
            prazo=prazo,
            situacao="aberta",
            criada_em=self._agora(),
        )
        self._db.add(meta)
        self._db.flush()
        self._dojos.auditar("meta.criada", dojo_id, "meta", meta.id)
        return ComAutor(meta, self._nome(self._eu))

    def metas(self, dojo_id: uuid.UUID, kendoca_id: uuid.UUID | None) -> list[ComAutor]:
        """As metas do aluno (a própria pessoa, sem `kendoca_id`), da mais nova para a mais antiga."""
        titular = self._titular(dojo_id, kendoca_id)
        linhas = self._db.execute(
            select(Meta, Usuario.nome)
            .join(Usuario, Usuario.id == Meta.professor_id)
            .where(Meta.dojo_id == dojo_id, Meta.kendoca_id == titular)
            .order_by(Meta.criada_em.desc(), Meta.id)
        )
        return [ComAutor(m, nome) for m, nome in linhas]

    def alterar_meta(self, dojo_id: uuid.UUID, meta_id: uuid.UUID, situacao: str) -> ComAutor:
        acesso = self._abrir(dojo_id, PROFESSOR, "escrever_metas")
        meta = self._db.get(Meta, meta_id)
        if meta is None or meta.dojo_id != dojo_id:
            raise self._dojos.negar("nao-encontrado", dojo_id, "meta", meta_id)
        if meta.professor_id != self._eu:
            raise self._dojos.negar("sem-permissao", dojo_id, "meta", meta_id)
        self._aluno(acesso, meta.kendoca_id, "meta")
        if meta.situacao != "aberta":
            raise ErroEnsino("meta-encerrada")
        meta.situacao = situacao
        meta.encerrada_em = self._agora()
        self._dojos.auditar("meta.alterada", dojo_id, "meta", meta_id)
        return ComAutor(meta, self._nome(self._eu))

    # --- Pareceres -------------------------------------------------------------------------------------------

    def criar_parecer(
        self,
        dojo_id: uuid.UUID,
        kendoca_id: uuid.UUID,
        tipo: str,
        texto: str,
        sessao_id: uuid.UUID | None,
        analise_id: uuid.UUID | None,
    ) -> ComAutor:
        self._aluno(self._abrir(dojo_id, PROFESSOR, "escrever_metas"), kendoca_id, "parecer")
        self._conferir_ligacao(dojo_id, kendoca_id, sessao_id, analise_id)
        parecer = Parecer(
            id=uuid.uuid4(),
            dojo_id=dojo_id,
            kendoca_id=kendoca_id,
            autor_id=self._eu,
            tipo=tipo,
            texto=texto,
            sessao_id=sessao_id,
            analise_id=analise_id,
            criada_em=self._agora(),
        )
        self._db.add(parecer)
        self._db.flush()
        self._dojos.auditar("parecer.criado", dojo_id, "parecer", parecer.id)
        return ComAutor(parecer, self._nome(self._eu))

    def pareceres(
        self, dojo_id: uuid.UUID, kendoca_id: uuid.UUID | None, limite: int, antes: datetime | None
    ) -> list[ComAutor]:
        """Os pareceres do aluno (a própria pessoa, sem `kendoca_id`), do mais novo para o mais antigo."""
        titular = self._titular(dojo_id, kendoca_id)
        consulta = (
            select(Parecer, Usuario.nome)
            .join(Usuario, Usuario.id == Parecer.autor_id)
            .where(Parecer.dojo_id == dojo_id, Parecer.kendoca_id == titular)
        )
        if antes is not None:
            consulta = consulta.where(Parecer.criada_em < antes)
        consulta = consulta.order_by(Parecer.criada_em.desc(), Parecer.id).limit(limite)
        return [ComAutor(p, nome) for p, nome in self._db.execute(consulta)]
