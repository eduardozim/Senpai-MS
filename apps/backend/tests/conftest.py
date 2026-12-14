"""Fixtures do backend.

Testes `postgres` usam a `SENPAI_DATABASE_URL`. Sem ela, se pulam; com `SENPAI_REQUIRE_POSTGRES=1` (CI), falham.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from alembic.config import Config

from senpai_backend.db import DATABASE_URL_ENV, database_url

BACKEND_DIR = Path(__file__).resolve().parents[1]
REQUIRE_ENV = "SENPAI_REQUIRE_POSTGRES"


@pytest.fixture
def alembic_config() -> Config:
    return Config(str(BACKEND_DIR / "alembic.ini"))


@pytest.fixture
def postgres_url() -> str:
    """A URL do banco de teste; pula ou falha quando não há banco configurado."""
    if not os.environ.get(DATABASE_URL_ENV, "").strip():
        message = f"{DATABASE_URL_ENV} não definida: suba o PostgreSQL local (docs/SETUP.md, seção 13)"
        if os.environ.get(REQUIRE_ENV) == "1":
            pytest.fail(message)
        pytest.skip(message)
    return database_url().render_as_string(hide_password=False)
