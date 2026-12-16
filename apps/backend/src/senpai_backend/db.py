"""Conexão com o PostgreSQL do SenpAI (F05-02, #88).

- **URL:** vem só da variável `SENPAI_DATABASE_URL` (decisão H4), nunca de arquivo versionado (ADR 0007).
- **Driver:** só `postgresql+psycopg` (psycopg 3, decisão H1).
- **Senha:** nunca aparece em mensagens, logs ou exceções; use `safe_url` para mostrar a URL.
"""

from __future__ import annotations

import os
from collections.abc import Mapping

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

DATABASE_URL_ENV = "SENPAI_DATABASE_URL"
DRIVER = "postgresql+psycopg"
CONNECT_TIMEOUT_S = 10
POOL_TIMEOUT_S = 10


class DatabaseConfigError(ValueError):
    """A configuração do banco está ausente ou inválida. A mensagem nunca contém a senha."""


def database_url(env: Mapping[str, str] | None = None) -> URL:
    """Lê e valida a URL do banco. Sem `env`, usa as variáveis do processo."""
    source = os.environ if env is None else env
    raw = source.get(DATABASE_URL_ENV, "").strip()
    if not raw:
        raise DatabaseConfigError(f"{DATABASE_URL_ENV} não está definida (veja docs/SETUP.md, seção 13).")
    try:
        url = make_url(raw)
    except ArgumentError:
        # `from None`: a exceção original repete a URL, com a senha.
        raise DatabaseConfigError(f"{DATABASE_URL_ENV} não é uma URL válida.") from None
    if url.drivername != DRIVER:
        raise DatabaseConfigError(f"{DATABASE_URL_ENV} deve começar com {DRIVER}://; recebido: {url.drivername}://.")
    if not url.database:
        raise DatabaseConfigError(f"{DATABASE_URL_ENV} não indica o banco.")
    return url


def safe_url(url: URL) -> str:
    """A URL sem a senha, para mensagens e logs."""
    return url.render_as_string(hide_password=True)


def create_db_engine(url: URL | None = None, *, conexoes: int | None = None) -> Engine:
    """Cria o engine sem conectar. Parâmetros de SQL não aparecem em mensagens de erro.

    Com `conexoes` (a API, #131), o pool tem exatamente esse tamanho, sem conexões extras, e desiste em
    `POOL_TIMEOUT_S`; sem ele, valem os padrões do SQLAlchemy.
    """
    pool: dict[str, int] = {}
    if conexoes is not None:
        pool = {"pool_size": conexoes, "max_overflow": 0, "pool_timeout": POOL_TIMEOUT_S}
    return create_engine(
        database_url() if url is None else url,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"connect_timeout": CONNECT_TIMEOUT_S},
        **pool,
    )


def server_version(engine: Engine) -> str:
    """Conecta e devolve a versão do servidor, como `17.12 (Debian 17.12-1.pgdg13+1)`."""
    with engine.connect() as conn:
        return str(conn.execute(text("SHOW server_version")).scalar_one())
