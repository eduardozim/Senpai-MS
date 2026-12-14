"""Base dos modelos do banco (F05-03, #90).

- **Schemas** (decisão I1): `app` para o domínio do produto e `legado` para a importação do Streamlit.
- **Nomes de restrições:** convenção fixa, para que as migrações sejam estáveis e o `alembic check` não acuse diferença.
- **Enumerações:** `text` com `CHECK`, mais fácil de migrar que um `ENUM` do PostgreSQL.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, MetaData, Uuid, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

SCHEMA_APP = "app"
SCHEMA_LEGADO = "legado"
SCHEMAS = (SCHEMA_APP, SCHEMA_LEGADO)

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "pk": "pk_%(table_name)s",
}

SHA256_PATTERN = "^[0-9a-f]{64}$"


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def uuid_pk() -> Mapped[uuid.UUID]:
    """Chave UUID gerada pelo banco (`gen_random_uuid()`, nativa desde o PostgreSQL 13)."""
    return mapped_column(Uuid, primary_key=True, server_default=text("gen_random_uuid()"))


def created_at() -> Mapped[datetime]:
    """Momento da gravação, com fuso (`timestamptz`)."""
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


def one_of(column: str, values: Iterable[str], name: str) -> CheckConstraint:
    """`CHECK (coluna IN (...))` com nome estável."""
    options = ", ".join("'" + value.replace("'", "''") + "'" for value in values)
    return CheckConstraint(f"{column} IN ({options})", name=name)


def sha256_check(column: str = "sha256") -> CheckConstraint:
    return CheckConstraint(f"{column} ~ '{SHA256_PATTERN}'", name=f"{column}_hex")
