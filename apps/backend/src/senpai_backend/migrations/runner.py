"""Execução das migrações pelo Alembic (F05-02, #88). Chamado pelo `env.py`.

- **Online:** conecta pela `SENPAI_DATABASE_URL`, com uma transação por revisão.
- **Offline (`--sql`):** gera o SQL só com o dialeto, sem URL e sem conexão.
- **Metadados:** os modelos de `senpai_backend.models` (F05-03, #90); o autogenerate e o `alembic check` só olham
  os schemas `app` e `legado` (decisão I1).
"""

from __future__ import annotations

from typing import Literal

from alembic import context

from senpai_backend.db import create_db_engine
from senpai_backend.models import SCHEMAS, Base

target_metadata = Base.metadata

NameType = Literal[
    "schema", "table", "column", "index", "unique_constraint", "foreign_key_constraint", "check_constraint"
]


def include_name(name: str | None, type_: NameType, parent_names: object) -> bool:
    """Compara só os schemas do SenpAI; o `public` guarda apenas a `alembic_version`."""
    if type_ == "schema":
        return name in SCHEMAS
    return True


def run_migrations_offline() -> None:
    context.configure(
        dialect_name="postgresql",
        target_metadata=target_metadata,
        include_schemas=True,
        include_name=include_name,
        literal_binds=True,
        transaction_per_migration=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_db_engine()
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                include_schemas=True,
                include_name=include_name,
                transaction_per_migration=True,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


def run() -> None:
    if context.is_offline_mode():
        run_migrations_offline()
    else:
        run_migrations_online()
