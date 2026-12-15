"""Operações da plataforma pela linha de comando, com o usuário dono do banco (F06-04, #110; Q1 e Q2).

- **Administrador** (Q1): nenhuma rota da API concede o papel. A concessão e a revogação ficam na auditoria, sem
  e-mail.
- **Senha do `senpai_app`** (Q2): vem de `SENPAI_APP_DB_PASSWORD`. O comando manda ao servidor só o verificador
  SCRAM-SHA-256, calculado no cliente pela libpq; a senha não aparece no SQL, em logs nem na saída.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any, Literal, cast

import psycopg
from psycopg import sql
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from senpai_backend import auditoria
from senpai_backend.identidade.erros import ErroIdentidade
from senpai_backend.identidade.servico import normalizar_email
from senpai_backend.models.dominio import Usuario
from senpai_backend.models.identidade import AdministradorPlataforma

PAPEL_APP = "senpai_app"
SENHA_APP_ENV = "SENPAI_APP_DB_PASSWORD"
# A senha entra na URL do Compose: só caracteres que não precisam de escape, e no mínimo 24.
_SENHA_APP = re.compile(r"[A-Za-z0-9_-]{24,256}")

Resultado = Literal["concedido", "ja-era", "revogado", "nao-era"]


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
