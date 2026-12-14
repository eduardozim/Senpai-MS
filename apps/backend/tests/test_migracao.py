"""Migração inicial: upgrade, `alembic check`, downgrade e upgrade de novo, num banco temporário (I6)."""

from __future__ import annotations

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect, text

from senpai_backend.models import SCHEMAS

pytestmark = pytest.mark.postgres


def _schemas(engine: Engine) -> set[str]:
    return set(inspect(engine).get_schema_names()) & set(SCHEMAS)


def _version(engine: Engine) -> list[str]:
    with engine.connect() as conn:
        return [row[0] for row in conn.execute(text("SELECT version_num FROM alembic_version"))]


def test_upgrade_check_downgrade_upgrade(temp_engine: Engine, alembic_config: Config) -> None:
    command.upgrade(alembic_config, "head")
    assert _schemas(temp_engine) == {"app", "legado"}
    assert len(_version(temp_engine)) == 1

    # Modelos e migração descrevem o mesmo esquema: o autogenerate não encontra diferença.
    command.check(alembic_config)

    # Rollback do esquema: nada sobra nos schemas do SenpAI.
    command.downgrade(alembic_config, "base")
    temp_engine.dispose()
    assert _schemas(temp_engine) == set()
    assert _version(temp_engine) == []

    # E o upgrade funciona de novo depois do downgrade.
    command.upgrade(alembic_config, "head")
    temp_engine.dispose()
    assert _schemas(temp_engine) == {"app", "legado"}
    command.check(alembic_config)
