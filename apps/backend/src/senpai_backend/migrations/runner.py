"""Execução das migrações pelo Alembic (F05-02, #88). Chamado pelo `env.py`.

- **Online:** conecta pela `SENPAI_DATABASE_URL`, com uma transação por revisão.
- **Offline (`--sql`):** gera o SQL só com o dialeto, sem URL e sem conexão.
- **Metadados:** nenhum até a F05-03, que cria o esquema.
"""

from __future__ import annotations

from alembic import context

from senpai_backend.db import create_db_engine

# O MetaData do esquema entra na F05-03; até lá, sem autogenerate.
target_metadata = None


def run_migrations_offline() -> None:
    context.configure(
        dialect_name="postgresql",
        target_metadata=target_metadata,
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
