"""Integração com um PostgreSQL real (Compose local ou CI). Só leitura: nenhuma tabela é criada na F05-02."""

from __future__ import annotations

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from senpai_backend import cli
from senpai_backend.db import create_db_engine, database_url, server_version

pytestmark = pytest.mark.postgres


def test_server_is_postgres_17(postgres_url: str) -> None:
    engine = create_db_engine()
    try:
        assert server_version(engine).startswith("17.")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT current_setting('server_encoding')")).scalar_one() == "UTF8"
    finally:
        engine.dispose()


def test_cli_verificar(postgres_url: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["verificar"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("conectado a postgresql+psycopg://")
    assert ": PostgreSQL 17." in out
    password = database_url().password
    assert password is None or password not in out


def test_alembic_upgrade_head_without_revisions(postgres_url: str, alembic_config: Config) -> None:
    # Sem revisões, o upgrade não cria nada: nem a tabela alembic_version.
    command.upgrade(alembic_config, "head")
    engine = create_db_engine()
    try:
        assert "alembic_version" not in inspect(engine).get_table_names()
    finally:
        engine.dispose()
