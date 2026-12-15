"""Migrações: upgrade, `alembic check`, downgrade e upgrade de novo, num banco temporário (I6)."""

from __future__ import annotations

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError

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


def test_rollback_guard_downgrade_keeps_data(temp_engine: Engine, alembic_config: Config) -> None:
    """A revisão da K1 (F05-05) sai e volta sem tocar nos dados; sem ela, o DELETE deixa de ser recusado."""
    command.upgrade(alembic_config, "head")
    with temp_engine.begin() as conn:
        lote = conn.execute(
            text(
                "INSERT INTO legado.lote_importacao (modo, commit_legado, sha256_arquivos, situacao) "
                "VALUES ('real', 'x', '{}'::jsonb, 'concluido') RETURNING id"
            )
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO legado.registro_legado (lote_id, dojo_id, arquivo, posicao, sha256, original, origem, "
                "licenca, bloqueado_treino, dado_pessoal) SELECT :l, id, 'data/a.json', '$', repeat('a', 64), "
                "'{}'::jsonb, 'legado', 'interna_legado', true, false FROM app.dojo"
            ),
            {"l": lote},
        )

    command.downgrade(alembic_config, "d47c711ce662")
    temp_engine.dispose()
    assert _version(temp_engine) == ["d47c711ce662"]
    with temp_engine.begin() as conn:
        assert conn.execute(text("SELECT count(*) FROM legado.registro_legado")).scalar_one() == 1
        triggers = conn.execute(
            text("SELECT count(*) FROM pg_trigger WHERE tgname LIKE 'so_rollback_%' OR tgname LIKE 'recusa_truncate_%'")
        ).scalar_one()
        assert triggers == 1  # só o da auditoria, da revisão inicial

    command.upgrade(alembic_config, "head")
    temp_engine.dispose()
    with (
        pytest.raises(IntegrityError, match="só aceita DELETE no rollback do próprio lote"),
        temp_engine.begin() as conn,
    ):
        conn.execute(text("DELETE FROM legado.registro_legado"))
    command.downgrade(alembic_config, "base")
