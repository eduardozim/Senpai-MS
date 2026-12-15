"""Fixtures do backend.

- Testes `postgres` usam a `SENPAI_DATABASE_URL`. Sem ela, se pulam; com `SENPAI_REQUIRE_POSTGRES=1` (CI), falham.
- Testes que mexem no esquema rodam num banco temporário, criado e apagado aqui; nunca no banco configurado
  (decisão I6, F05-03, #90).
- A API roda como um papel de teste, membro do `senpai_app` (F06-04, #110), criado com senha aleatória e apagado
  no fim da sessão. A senha do `senpai_app` de verdade nunca muda nos testes.
"""

from __future__ import annotations

import os
import secrets
import subprocess
from collections.abc import Iterator
from pathlib import Path

import legado_sintetico as ls
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import URL

from senpai_backend.db import DATABASE_URL_ENV, create_db_engine, database_url

BACKEND_DIR = Path(__file__).resolve().parents[1]
REQUIRE_ENV = "SENPAI_REQUIRE_POSTGRES"
TEMP_DB_PREFIX = "senpai_teste_"
PAPEL_APP = "senpai_app"


@pytest.fixture
def alembic_config() -> Config:
    return Config(str(BACKEND_DIR / "alembic.ini"))


def _require_postgres() -> None:
    if not os.environ.get(DATABASE_URL_ENV, "").strip():
        message = f"{DATABASE_URL_ENV} não definida: suba o PostgreSQL local (docs/SETUP.md, seção 13)"
        if os.environ.get(REQUIRE_ENV) == "1":
            pytest.fail(message)
        pytest.skip(message)


@pytest.fixture
def postgres_url() -> str:
    """A URL do banco configurado; pula ou falha quando não há banco. Use só para leitura."""
    _require_postgres()
    return database_url().render_as_string(hide_password=False)


@pytest.fixture(scope="module")
def temp_database() -> Iterator[str]:
    """Cria um banco vazio só para o módulo de teste, aponta a `SENPAI_DATABASE_URL` para ele e o apaga no fim."""
    _require_postgres()
    configured = database_url()
    name = TEMP_DB_PREFIX + secrets.token_hex(6)
    admin = create_engine(configured, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    temp_url = configured.set(database=name).render_as_string(hide_password=False)
    try:
        with pytest.MonkeyPatch.context() as patch:
            patch.setenv(DATABASE_URL_ENV, temp_url)
            yield name
    finally:
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        admin.dispose()


@pytest.fixture
def temp_engine(temp_database: str) -> Iterator[Engine]:
    engine = create_db_engine()
    assert engine.url.database == temp_database
    try:
        yield engine
    finally:
        engine.dispose()


_CRIAR_PAPEL_APP = text(
    "DO $$ BEGIN "
    f"IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = '{PAPEL_APP}') THEN "
    f"CREATE ROLE {PAPEL_APP} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; "
    "END IF; END $$"
)


@pytest.fixture(scope="session")
def _papel_teste() -> Iterator[tuple[str, str, Engine]]:
    _require_postgres()
    nome = "senpai_teste_app_" + secrets.token_hex(4)
    senha = secrets.token_urlsafe(24)
    admin = create_engine(database_url(), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f"CREATE ROLE {nome} LOGIN PASSWORD '{senha}'"))
    try:
        yield nome, senha, admin
    finally:
        with admin.connect() as conn:
            conn.execute(text(f"DROP ROLE IF EXISTS {nome}"))
        admin.dispose()


@pytest.fixture
def papel_app(_papel_teste: tuple[str, str, Engine]) -> tuple[str, str]:
    """Nome e senha de um papel de login, membro do `senpai_app`, só para os testes.

    O `senpai_app` é o mesmo que a migração da F06-04 cria. A pertença é conferida a cada teste: o downgrade da
    migração pode remover o `senpai_app` do servidor, e o upgrade o cria de novo, sem membros.
    """
    nome, senha, admin = _papel_teste
    with admin.connect() as conn:
        conn.execute(_CRIAR_PAPEL_APP)
        conn.execute(text(f"GRANT {PAPEL_APP} TO {nome}"))
    return nome, senha


def como_app(url: URL, papel: tuple[str, str]) -> URL:
    """A mesma URL, com o papel de teste da aplicação no lugar do dono."""
    return url.set(username=papel[0], password=papel[1])


# --- Legado (F05-04 e F05-05) ------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def legado_template(temp_database: str) -> str:
    """O banco temporário do módulo, migrado; serve de modelo para um banco novo por teste."""
    command.upgrade(Config(str(BACKEND_DIR / "alembic.ini")), "head")
    return temp_database


@pytest.fixture
def legado_engine(legado_template: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    """Banco novo para o teste, clonado do modelo migrado; a `SENPAI_DATABASE_URL` aponta para ele."""
    template_url = database_url()
    name = f"{legado_template}_c{secrets.token_hex(3)}"
    admin = create_engine(template_url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}" TEMPLATE "{legado_template}"'))
    monkeypatch.setenv(DATABASE_URL_ENV, template_url.set(database=name).render_as_string(hide_password=False))
    eng = create_db_engine()
    try:
        yield eng
    finally:
        eng.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        admin.dispose()


def git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=teste", "-c", "user.email=teste@example.invalid", "-C", str(cwd), *args],
        check=True,
        capture_output=True,
    )


@pytest.fixture
def legado_repo(tmp_path: Path) -> Path:
    """Repositório Git com o legado sintético em `legacy/`, tudo commitado. Devolve a pasta `legacy/`."""
    raiz = tmp_path / "repo"
    legado = ls.escrever(raiz / "legacy")
    (raiz / ".gitignore").write_text("legacy/data/ignorado.json\n", encoding="utf-8")
    git(raiz, "init", "-q")
    git(raiz, "add", ".")
    git(raiz, "commit", "-q", "-m", "legado sintético")
    return legado
