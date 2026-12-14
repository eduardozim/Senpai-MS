"""Configuração da conexão, sem banco."""

from __future__ import annotations

import importlib
import re
import runpy
import traceback

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory

from senpai_backend import cli
from senpai_backend.db import (
    DATABASE_URL_ENV,
    DatabaseConfigError,
    create_db_engine,
    database_url,
    safe_url,
)

SECRET = "S3nha-Que-Nao-Vaza"
GOOD = f"postgresql+psycopg://senpai:{SECRET}@127.0.0.1:5432/senpai_db"


def _full_text(exc: BaseException) -> str:
    return "".join(traceback.format_exception(exc))


def test_valid_url() -> None:
    url = database_url({DATABASE_URL_ENV: f"  {GOOD}  "})
    assert url.drivername == "postgresql+psycopg"
    assert (url.host, url.port, url.database, url.username) == ("127.0.0.1", 5432, "senpai_db", "senpai")


def test_reads_process_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(DATABASE_URL_ENV, GOOD)
    assert database_url().database == "senpai_db"


@pytest.mark.parametrize(
    ("raw", "fragment"),
    [
        ("", "não está definida"),
        ("   ", "não está definida"),
        (f"isto não é url {SECRET}", "não é uma URL válida"),
        (f"postgresql://senpai:{SECRET}@127.0.0.1/senpai_db", "deve começar com postgresql+psycopg://"),
        (f"postgresql+psycopg2://senpai:{SECRET}@127.0.0.1/senpai_db", "recebido: postgresql+psycopg2://"),
        ("sqlite:///senpai.db", "recebido: sqlite://"),
        (f"postgresql+psycopg://senpai:{SECRET}@127.0.0.1:5432", "não indica o banco"),
    ],
)
def test_invalid_url_never_shows_password(raw: str, fragment: str) -> None:
    with pytest.raises(DatabaseConfigError, match=re.escape(fragment)) as info:
        database_url({DATABASE_URL_ENV: raw})
    assert SECRET not in _full_text(info.value)


def test_missing_variable() -> None:
    with pytest.raises(DatabaseConfigError, match="não está definida"):
        database_url({})


def test_safe_url_hides_password() -> None:
    text = safe_url(database_url({DATABASE_URL_ENV: GOOD}))
    assert SECRET not in text
    assert text == "postgresql+psycopg://senpai:***@127.0.0.1:5432/senpai_db"


def test_engine_is_lazy_and_hides_password(monkeypatch: pytest.MonkeyPatch) -> None:
    # Porta 9 (discard) e nenhuma conexão: o engine não conecta ao ser criado.
    monkeypatch.setenv(DATABASE_URL_ENV, GOOD.replace("5432", "9"))
    engine = create_db_engine()
    try:
        assert SECRET not in repr(engine)
        assert engine.url.port == 9
        assert engine.dialect.name == "postgresql"
        assert engine.dialect.driver == "psycopg"
    finally:
        engine.dispose()


def test_cli_config_error(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv(DATABASE_URL_ENV, f"postgresql://senpai:{SECRET}@127.0.0.1/senpai_db")
    assert cli.main(["verificar"]) == 2
    out = capsys.readouterr()
    assert "erro de configuração" in out.err
    assert SECRET not in out.err + out.out


def test_cli_connection_error(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    # Porta 1 em 127.0.0.1: recusa imediata, sem banco.
    monkeypatch.setenv(DATABASE_URL_ENV, GOOD.replace("5432", "1"))
    assert cli.main(["verificar"]) == 1
    out = capsys.readouterr()
    assert out.err.startswith("falha na conexão com postgresql+psycopg://senpai:***@127.0.0.1:1/senpai_db: ")
    assert SECRET not in out.err + out.out


def test_cli_requires_command() -> None:
    with pytest.raises(SystemExit) as info:
        cli.main([])
    assert info.value.code == 2


def test_module_entry_point(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv(DATABASE_URL_ENV, "")
    monkeypatch.setattr("sys.argv", ["senpai_backend", "verificar"])
    with pytest.raises(SystemExit) as info:
        runpy.run_module("senpai_backend", run_name="__main__")
    assert info.value.code == 2
    assert "não está definida" in capsys.readouterr().err
    # Importado sem ser o programa principal, não executa nada.
    importlib.import_module("senpai_backend.__main__")


def test_single_linear_head(alembic_config: Config) -> None:
    # F05-03: uma única revisão inicial, sem ramificações.
    script = ScriptDirectory.from_config(alembic_config)
    heads = script.get_heads()
    assert len(heads) == 1
    assert [rev.down_revision for rev in script.walk_revisions()][-1] is None


def test_offline_sql_needs_no_url(
    alembic_config: Config, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from alembic import command

    monkeypatch.delenv(DATABASE_URL_ENV, raising=False)
    # O modo offline gera o SQL só com o dialeto, sem URL e sem conexão.
    command.upgrade(alembic_config, "head", sql=True)
    out = capsys.readouterr().out
    assert "CREATE SCHEMA app;" in out
    assert "CREATE TABLE legado.registro_legado" in out
    assert "CREATE TRIGGER recusa_truncate_auditoria" in out
    assert "INSERT INTO app.dojo" in out
