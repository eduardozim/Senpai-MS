"""Integração com um PostgreSQL real (Compose local ou CI): conexão e comando `verificar`. Só leitura."""

from __future__ import annotations

import pytest
from sqlalchemy import text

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
