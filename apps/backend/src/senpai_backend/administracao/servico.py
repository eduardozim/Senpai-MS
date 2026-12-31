"""Casos de uso da administração da plataforma pela API (F06-08b, #126; decisões V1 a V5).

- **Quem:** só o administrador da plataforma. Qualquer outra conta recebe `sem-permissao`, com `acesso.negado` na
  auditoria.
- **Dojos** (V1): `app.dojos_da_plataforma`, só com metadados e contagens, sem nomes nem e-mails; o dojo técnico do
  legado fica de fora. Paginação por `criado_em` e `id`, do mais novo para o mais antigo.
- **Contas** (#281, etapa 2; CT1 a CT7): a lista fica em `contas.py`. Cada consulta fica na auditoria
  (`plataforma.contas_consultadas`), só com quem consultou e quando, sem o texto buscado.
- **Auditoria** (#281, etapa 3; AU1 a AU8): a trilha da plataforma toda fica em `trilha.py`. Cada consulta também fica
  registrada (`plataforma.auditoria_consultada`), sem os filtros usados.
- **Perfis e permissões** (#281, etapa 4b; PC1 a PC12): as regras ficam em `dojos/permissoes.py`. Cada mudança fica na
  auditoria, com a permissão no tipo do alvo (`permissao_convidar`) e o perfil no ID.
- **Perfis criados** (etapa 4c; PD1 a PD4): criar, renomear e excluir. Sensei e Gestor não se renomeiam nem se excluem.
- **Suspensão** (V2 a V5): pela API, ninguém suspende a si mesmo nem outro administrador (`sem-permissao`); isso só
  pela linha de comando (V6). As regras ficam em `suspensao.py`.
- **Configurações** (#316): a validade do MFA por navegador. Mudar exige a senha e o código do administrador; o valor
  novo vai no tipo do alvo da auditoria (`validade_mfa_24h`), porque a trilha não guarda conteúdo.
- **Reinício do MFA** (MFA-2, #164; D2): só o administrador reinicia o MFA de outra conta, com as mesmas recusas da
  suspensão. A regra fica em `identidade/mfa.py`; a auditoria é `plataforma.mfa_reiniciado`.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from senpai_backend import auditoria
from senpai_backend.administracao import contas, suspensao, trilha
from senpai_backend.administracao.erros import ErroAdministracao
from senpai_backend.dojos import permissoes
from senpai_backend.identidade import mfa, navegador
from senpai_backend.identidade.email import EnviadorEmail
from senpai_backend.identidade.servico import Autenticacao
from senpai_backend.models.acesso import PerfilAcesso
from senpai_backend.models.dominio import Usuario
from senpai_backend.models.identidade import AdministradorPlataforma, AjusteIdentidade

_DOJOS = text("SELECT * FROM app.dojos_da_plataforma(:antes, :antes_id, :limite, :agora)")


@dataclass(frozen=True)
class DojoPlataforma:
    id: uuid.UUID
    nome: str
    criado_em: datetime
    gestores: int
    professores: int
    kendocas: int
    convites_pendentes: int


class Administracao:
    def __init__(
        self,
        db: Session,
        auth: Autenticacao,
        agora: Callable[[], datetime],
        email: EnviadorEmail,
        app_url: str,
        idade_minima: int,
    ) -> None:
        self._db = db
        self._eu = auth.usuario
        self._agora = agora
        self._email = email
        self._app_url = app_url
        self._idade_minima = idade_minima

    def _negar(self, alvo_tipo: str, alvo_id: uuid.UUID | None) -> ErroAdministracao:
        auditoria.registrar(self._db, "acesso.negado", ator_id=self._eu.id, alvo_tipo=alvo_tipo, alvo_id=alvo_id)
        self._db.commit()
        return ErroAdministracao("sem-permissao")

    def _administrador(self, usuario_id: uuid.UUID) -> bool:
        return self._db.get(AdministradorPlataforma, usuario_id) is not None

    def _exigir(self, alvo_tipo: str, alvo_id: uuid.UUID | None) -> None:
        if not self._administrador(self._eu.id):
            raise self._negar(alvo_tipo, alvo_id)

    def dojos(self, antes: datetime | None, antes_id: uuid.UUID | None, limite: int) -> list[DojoPlataforma]:
        self._exigir("dojo", None)
        linhas = self._db.execute(
            _DOJOS, {"antes": antes, "antes_id": antes_id, "limite": limite, "agora": self._agora()}
        )
        return [DojoPlataforma(*linha) for linha in linhas]

    def contas(
        self, filtros: contas.Filtros, antes: datetime | None, antes_id: uuid.UUID | None, limite: int
    ) -> list[contas.Conta]:
        self._exigir("usuario", None)
        lista = contas.listar(self._db, self._agora(), self._idade_minima, filtros, antes, antes_id, limite)
        auditoria.registrar(
            self._db, "plataforma.contas_consultadas", ator_id=self._eu.id, alvo_tipo="usuario", alvo_id=None
        )
        return lista

    def auditoria(
        self, filtros: trilha.Filtros, antes: datetime | None, antes_id: uuid.UUID | None, limite: int
    ) -> list[trilha.Registro]:
        self._exigir("auditoria", None)
        registros = trilha.listar(self._db, filtros, antes, antes_id, limite)
        auditoria.registrar(
            self._db, "plataforma.auditoria_consultada", ator_id=self._eu.id, alvo_tipo="auditoria", alvo_id=None
        )
        return registros

    def perfis(self) -> list[permissoes.Perfil]:
        self._exigir("perfil_acesso", None)
        return permissoes.perfis(self._db, self._agora())

    def mudar_permissao(self, perfil_id: uuid.UUID, permissao: str, ligada: bool) -> permissoes.Perfil:
        """Repetir o valor atual não muda nada nem vai para a auditoria."""
        self._exigir("perfil_acesso", perfil_id)
        mudanca = permissoes.mudar(self._db, perfil_id, permissao, ligada, self._agora)
        if mudanca is None:
            raise ErroAdministracao("nao-encontrado")
        perfil, mudou = mudanca
        if mudou:
            auditoria.registrar(
                self._db,
                "plataforma.permissao_ligada" if ligada else "plataforma.permissao_desligada",
                ator_id=self._eu.id,
                alvo_tipo=f"permissao_{permissao}",
                alvo_id=perfil_id,
            )
        return perfil

    def _auditar_perfil(self, acao: str, perfil_id: uuid.UUID) -> None:
        auditoria.registrar(self._db, acao, ator_id=self._eu.id, alvo_tipo="perfil_acesso", alvo_id=perfil_id)

    def _nome(self, nome: str) -> str:
        nome = permissoes.normalizar_nome(nome)
        if permissoes.nome_reservado(nome):
            raise ErroAdministracao("nome-de-perfil-indisponivel")
        return nome

    def _com_nome_livre(self, gravar: Callable[[], permissoes.Perfil]) -> permissoes.Perfil:
        """O índice único decide, também com dois administradores ao mesmo tempo."""
        try:
            with self._db.begin_nested():
                return gravar()
        except IntegrityError as exc:
            if getattr(getattr(exc.orig, "diag", None), "constraint_name", None) == "uq_perfil_acesso_nome":
                raise ErroAdministracao("nome-de-perfil-indisponivel") from None
            raise

    def criar_perfil(self, nome: str, papel_base: str, ligadas: frozenset[str]) -> permissoes.Perfil:
        self._exigir("perfil_acesso", None)
        nome = self._nome(nome)
        if not ligadas <= permissoes.DO_PAPEL[papel_base]:
            raise ErroAdministracao("permissao-de-outro-papel")
        perfil = self._com_nome_livre(lambda: permissoes.criar(self._db, nome, papel_base, ligadas, self._agora()))
        self._auditar_perfil("plataforma.perfil_criado", perfil.id)
        return perfil

    def renomear_perfil(self, perfil_id: uuid.UUID, nome: str) -> permissoes.Perfil:
        """Repetir o nome atual não vai para a auditoria."""
        self._exigir("perfil_acesso", perfil_id)
        linha = self._db.get(PerfilAcesso, perfil_id)
        if linha is None or linha.arquivado_em is not None:
            raise ErroAdministracao("nao-encontrado")
        if linha.sistema:
            raise ErroAdministracao("perfil-original")
        nome = self._nome(nome)
        mudou = linha.nome != nome
        perfil = self._com_nome_livre(lambda: permissoes.renomear(self._db, linha, nome, self._agora()))
        if mudou:
            self._auditar_perfil("plataforma.perfil_renomeado", perfil_id)
        return perfil

    def excluir_perfil(self, perfil_id: uuid.UUID) -> None:
        self._exigir("perfil_acesso", perfil_id)
        recusa = permissoes.arquivar(self._db, perfil_id, self._agora())
        if recusa is not None:
            raise ErroAdministracao(recusa)
        self._auditar_perfil("plataforma.perfil_excluido", perfil_id)

    def configuracoes(self) -> AjusteIdentidade:
        self._exigir("configuracao", None)
        return navegador.ajuste(self._db)

    def mudar_validade_mfa(self, horas: int, confirmar: Callable[[], None]) -> AjusteIdentidade:
        """`confirmar` confere a senha e o código (MV5). Repetir o valor atual não vai para a auditoria."""
        self._exigir("configuracao", None)
        confirmar()
        ajuste = navegador.ajuste(self._db, travar=True)
        if ajuste.validade_mfa_h != horas:
            ajuste.validade_mfa_h = horas
            ajuste.alterado_em = self._agora()
            auditoria.registrar(
                self._db,
                "plataforma.validade_mfa_alterada",
                ator_id=self._eu.id,
                alvo_tipo=f"validade_mfa_{horas}h",
                alvo_id=None,
            )
        return ajuste

    def _alvo(self, usuario_id: uuid.UUID) -> Usuario:
        self._exigir("usuario", usuario_id)
        usuario = self._db.get(Usuario, usuario_id, with_for_update=True)
        if usuario is None:
            raise ErroAdministracao("nao-encontrado")
        if usuario.id == self._eu.id or self._administrador(usuario.id):
            raise self._negar("usuario", usuario.id)
        return usuario

    def suspender(self, usuario_id: uuid.UUID, motivo: str) -> Usuario:
        usuario = self._alvo(usuario_id)
        suspensao.suspender(self._db, usuario, motivo, self._eu.id, self._agora())
        return usuario

    def reativar(self, usuario_id: uuid.UUID) -> Usuario:
        usuario = self._alvo(usuario_id)
        suspensao.reativar(self._db, usuario, self._eu.id, self._agora())
        return usuario

    def reiniciar_mfa(self, usuario_id: uuid.UUID) -> None:
        usuario = self._alvo(usuario_id)
        mfa.reiniciar(self._db, usuario, self._agora())
        auditoria.registrar(
            self._db, "plataforma.mfa_reiniciado", ator_id=self._eu.id, alvo_tipo="usuario", alvo_id=usuario.id
        )
        self._email.enviar(mfa.aviso(usuario, self._app_url))
