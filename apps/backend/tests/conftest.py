"""Fixtures do backend.

- Testes `postgres` usam a `SENPAI_DATABASE_URL`. Sem ela, se pulam; com `SENPAI_REQUIRE_POSTGRES=1` (CI), falham.
- Testes que mexem no esquema rodam num banco temporário, criado e apagado aqui; nunca no banco configurado
  (decisão I6, F05-03, #90).
"""

from __future__ import annotations

import os
import secrets
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text

from senpai_backend.db import DATABASE_URL_ENV, create_db_engine, database_url

BACKEND_DIR = Path(__file__).resolve().parents[1]
REQUIRE_ENV = "SENPAI_REQUIRE_POSTGRES"
TEMP_DB_PREFIX = "senpai_teste_"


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
