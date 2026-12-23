"""Operações da plataforma pela linha de comando, com o usuário dono do banco (F06-04, #110; Q1 e Q2).

- **Administrador** (Q1): nenhuma rota da API concede o papel. A concessão e a revogação ficam na auditoria, sem
  e-mail.
- **Data de nascimento** (F06-07c1, #118; T9): só a administração corrige, por aqui. A correção não transforma um
  adulto em menor (o menor entra pelo cadastro, com o responsável); se o menor passa a ser adulto, a tutela termina.
  Fica na auditoria, sem a data.
- **Suspensão** (F06-08b, #126; V6): suspende e reativa qualquer conta, inclusive de administradores, com o motivo da
  lista fechada. Reativa também o menor que ficou sem responsável (V7). As regras ficam em
  `administracao/suspensao.py`.
- **Graduação** (#173; ADR 0014): para a conta sem dojo, que a tela do dojo não mostra. Fica na auditoria, sem o
  valor.
- **Reinício do MFA** (MFA-2, #164): reinicia o MFA de qualquer conta, inclusive de administradores, e avisa a
  pessoa por e-mail depois do commit. A regra fica em `identidade/mfa.py`.
- **Senha do `senpai_app`** (Q2): vem de `SENPAI_APP_DB_PASSWORD`. O comando manda ao servidor só o verificador
  SCRAM-SHA-256, calculado no cliente pela libpq; a senha não aparece no SQL, em logs nem na saída.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any, Literal, cast

import psycopg
from psycopg import sql
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from senpai_backend import auditoria
from senpai_backend.administracao import suspensao
from senpai_backend.administracao.erros import ErroAdministracao
from senpai_backend.identidade import mfa
from senpai_backend.identidade.email import EnviadorEmail
from senpai_backend.identidade.erros import ErroIdentidade
from senpai_backend.identidade.servico import idade, normalizar_email
from senpai_backend.models.dominio import GRADES, Usuario
from senpai_backend.models.identidade import AdministradorPlataforma
from senpai_backend.privacidade import tutela

PAPEL_APP = "senpai_app"
SENHA_APP_ENV = "SENPAI_APP_DB_PASSWORD"
# A senha entra na URL do Compose: só caracteres que não precisam de escape, e no mínimo 24.
_SENHA_APP = re.compile(r"[A-Za-z0-9_-]{24,256}")

Resultado = Literal["concedido", "ja-era", "revogado", "nao-era"]
Correcao = Literal["corrigida", "igual"]
# `nao-informada` na linha de comando é o nulo do banco.
NAO_INFORMADA = "nao-informada"


class PlataformaError(Exception):
    """Falha de uma operação da plataforma. A mensagem nunca tem e-mail nem senha."""


def _usuario_ativo(db: Session, email: str) -> Usuario:
    try:
        normal = normalizar_email(email)
    except ErroIdentidade:
        raise PlataformaError("e-mail inválido") from None
    usuario = db.scalars(select(Usuario).where(Usuario.email == normal)).one_or_none()
    if usuario is None:
        raise PlataformaError("conta não encontrada")
    if usuario.situacao != "ativa":
        raise PlataformaError("a conta não está ativa (confirme o e-mail ou revise a suspensão)")
    return usuario


def _auditar(db: Session, acao: str, usuario: Usuario) -> None:
    auditoria.registrar(db, acao, ator_id=None, alvo_tipo="usuario", alvo_id=usuario.id)


def conceder_administrador(engine: Engine, email: str) -> Resultado:
    with Session(engine) as db, db.begin():
        usuario = _usuario_ativo(db, email)
        if db.get(AdministradorPlataforma, usuario.id) is not None:
            return "ja-era"
        db.add(AdministradorPlataforma(usuario_id=usuario.id))
        db.flush()
        _auditar(db, "plataforma.administrador_concedido", usuario)
    return "concedido"


def revogar_administrador(engine: Engine, email: str) -> Resultado:
    with Session(engine) as db, db.begin():
        usuario = _usuario_ativo(db, email)
        linha = db.get(AdministradorPlataforma, usuario.id)
        if linha is None:
            return "nao-era"
        db.delete(linha)
        db.flush()
        _auditar(db, "plataforma.administrador_revogado", usuario)
    return "revogado"


def corrigir_nascimento(engine: Engine, email: str, nascimento: date, idade_minima: int, agora: datetime) -> Correcao:
    hoje = agora.date()
    if nascimento > hoje or idade(nascimento, hoje) > 130:
        raise PlataformaError("data de nascimento inválida")
    with Session(engine) as db, db.begin():
        try:
            normal = normalizar_email(email)
        except ErroIdentidade:
            raise PlataformaError("e-mail inválido") from None
        usuario = db.scalars(select(Usuario).where(Usuario.email == normal).with_for_update()).one_or_none()
        if usuario is None:
            raise PlataformaError("conta não encontrada")
        if usuario.data_nascimento == nascimento:
            return "igual"
        era_menor = idade(usuario.data_nascimento, hoje) < idade_minima
        if not era_menor and idade(nascimento, hoje) < idade_minima:
            raise PlataformaError("a nova data torna a conta de menor de idade; o menor entra pelo cadastro, com o responsável")
        usuario.data_nascimento = nascimento
        usuario.atualizado_em = agora
        if idade(nascimento, hoje) >= idade_minima:
            tutela.encerrar(db, usuario, agora, None)
        _auditar(db, "plataforma.data_nascimento_corrigida", usuario)
    return "corrigida"


def atribuir_graduacao(engine: Engine, email: str, graduacao: str, agora: datetime) -> Correcao:
    valor = None if graduacao == NAO_INFORMADA else graduacao
    if valor is not None and valor not in GRADES:
        raise PlataformaError("graduação fora da lista")
    with Session(engine) as db, db.begin():
        usuario = _conta(db, email)
        if usuario.graduacao == valor:
            return "igual"
        usuario.graduacao = valor
        usuario.atualizado_em = agora
        _auditar(db, "plataforma.graduacao_alterada", usuario)
    return "corrigida"


def _conta(db: Session, email: str) -> Usuario:
    try:
        normal = normalizar_email(email)
    except ErroIdentidade:
        raise PlataformaError("e-mail inválido") from None
    usuario = db.scalars(select(Usuario).where(Usuario.email == normal).with_for_update()).one_or_none()
    if usuario is None:
        raise PlataformaError("conta não encontrada")
    return usuario


def suspender_conta(engine: Engine, email: str, motivo: str, agora: datetime) -> None:
    with Session(engine) as db, db.begin():
        try:
            suspensao.suspender(db, _conta(db, email), motivo, None, agora)
        except ErroAdministracao:
            raise PlataformaError("só uma conta ativa pode ser suspensa") from None


def reiniciar_mfa(engine: Engine, email: str, agora: datetime, enviador: EnviadorEmail, app_url: str) -> None:
    with Session(engine) as db, db.begin():
        usuario = _conta(db, email)
        try:
            mfa.reiniciar(db, usuario, agora)
        except ErroIdentidade:
            raise PlataformaError("a conta não tem MFA ativo") from None
        auditoria.registrar(db, "plataforma.mfa_reiniciado", ator_id=None, alvo_tipo="usuario", alvo_id=usuario.id)
        aviso = mfa.aviso(usuario, app_url)
    enviador.enviar(aviso)


def reativar_conta(engine: Engine, email: str, agora: datetime) -> None:
    with Session(engine) as db, db.begin():
        try:
            suspensao.reativar(db, _conta(db, email), None, agora, sem_responsavel=True)
        except ErroAdministracao:
            raise PlataformaError(
                "só uma conta suspensa pela administração, ou um menor sem responsável, pode ser reativada"
            ) from None


def senha_app(source: Mapping[str, str]) -> str:
    senha = source.get(SENHA_APP_ENV, "")
    if not _SENHA_APP.fullmatch(senha):
        raise PlataformaError(f"{SENHA_APP_ENV} ausente ou inválida: 24 a 256 caracteres entre A-Z, a-z, 0-9, _ e -")
    return senha


def definir_senha_app(engine: Engine, senha: str) -> None:
    """Liga o login do `senpai_app` com a senha dada. O papel precisa existir (migração da F06-04)."""
    with engine.connect() as conn:
        existe = conn.execute(text("SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = :p"), {"p": PAPEL_APP})
        if existe.first() is None:
            raise PlataformaError(f"o papel {PAPEL_APP} não existe: aplique as migrações antes")
        bruta = cast("psycopg.Connection[Any]", conn.connection.dbapi_connection)
        verificador = bruta.pgconn.encrypt_password(senha.encode(), PAPEL_APP.encode(), b"scram-sha-256").decode()
        comando = sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}").format(
            sql.Identifier(PAPEL_APP), sql.Literal(verificador)
        )
        bruta.execute(comando)
        conn.commit()
