"""Rollback por lote: o legado só aceita DELETE dentro do rollback do próprio lote.

F05-05, #96. Decisão K1 (docs/F05-banco-migracao.md):
- `legado.registro_legado` só aceita DELETE quando a transação declara o lote revertido
  (`set_config('senpai.reverter_lote', <id>, true)`) e a linha pertence a ele;
- as tabelas tipadas só aceitam DELETE durante um rollback (o CASCADE do registro);
- nenhuma das seis aceita TRUNCATE.

O downgrade só remove os triggers e as funções; não toca em dados.

Revision ID: a467db8067c2
Revises: d47c711ce662
Create Date: 2026-12-14 21:30:00.000000+00:00

"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "a467db8067c2"
down_revision: str | Sequence[str] | None = "d47c711ce662"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLLBACK_SETTING = "senpai.reverter_lote"

TYPED_TABLES = (
    "legado.revisao_golpe",
    "legado.curadoria",
    "legado.rotulo",
    "legado.otimizacao_perfil",
    "legado.video_internet",
)

RECORD_FUNCTION = f"""
CREATE FUNCTION legado.so_rollback_do_lote() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF current_setting('{ROLLBACK_SETTING}', true) IS DISTINCT FROM OLD.lote_id::text THEN
        RAISE EXCEPTION 'a tabela %.% só aceita DELETE no rollback do próprio lote', TG_TABLE_SCHEMA, TG_TABLE_NAME
            USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN OLD;
END;
$$
"""

TYPED_FUNCTION = f"""
CREATE FUNCTION legado.so_durante_rollback() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF coalesce(current_setting('{ROLLBACK_SETTING}', true), '') = '' THEN
        RAISE EXCEPTION 'a tabela %.% só aceita DELETE no rollback de um lote', TG_TABLE_SCHEMA, TG_TABLE_NAME
            USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN OLD;
END;
$$
"""


def _short(table: str) -> str:
    return table.split(".")[1]


def upgrade() -> None:
    op.execute(RECORD_FUNCTION)
    op.execute(TYPED_FUNCTION)
    op.execute(
        "CREATE TRIGGER so_rollback_registro_legado BEFORE DELETE ON legado.registro_legado "
        "FOR EACH ROW EXECUTE FUNCTION legado.so_rollback_do_lote()"
    )
    for table in TYPED_TABLES:
        op.execute(
            f"CREATE TRIGGER so_rollback_{_short(table)} BEFORE DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION legado.so_durante_rollback()"
        )
    for table in ("legado.registro_legado", *TYPED_TABLES):
        op.execute(
            f"CREATE TRIGGER recusa_truncate_{_short(table)} BEFORE TRUNCATE ON {table} "
            "FOR EACH STATEMENT EXECUTE FUNCTION app.recusa_alteracao()"
        )


def downgrade() -> None:
    for table in ("legado.registro_legado", *TYPED_TABLES):
        op.execute(f"DROP TRIGGER recusa_truncate_{_short(table)} ON {table}")
    for table in TYPED_TABLES:
        op.execute(f"DROP TRIGGER so_rollback_{_short(table)} ON {table}")
    op.execute("DROP TRIGGER so_rollback_registro_legado ON legado.registro_legado")
    op.execute("DROP FUNCTION legado.so_durante_rollback()")
    op.execute("DROP FUNCTION legado.so_rollback_do_lote()")
