"""Lado do kendoca na luta (#194).

- **Coluna:** `app.sessao_analise.lado`, `AKA` ou `SHIRO`; nulo quer dizer "não sei". As sessões que já existem
  ficam nulas: o painel continua somando os dois lados delas.
- **Restrições:** `ck_sessao_analise_lado` aceita só os dois valores; `ck_sessao_analise_lado_so_em_luta` deixa o
  treino sempre sem lado.
- O `senpai_app` já tem UPDATE em `app.sessao_analise` (F06-01); não há GRANT novo.
- **Downgrade:** apaga a coluna e as restrições; os lados gravados se perdem.

Revision ID: 5d8e2b7c4a19
Revises: a24af0487aef
Create Date: 2026-12-23 12:00:00+00:00

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "5d8e2b7c4a19"
down_revision: str | Sequence[str] | None = "a24af0487aef"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("sessao_analise", sa.Column("lado", sa.Text(), nullable=True), schema="app")
    op.create_check_constraint(
        op.f("ck_sessao_analise_lado"), "sessao_analise", "lado IN ('AKA', 'SHIRO')", schema="app"
    )
    op.create_check_constraint(
        op.f("ck_sessao_analise_lado_so_em_luta"), "sessao_analise", "lado IS NULL OR tipo = 'luta'", schema="app"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_sessao_analise_lado_so_em_luta"), "sessao_analise", type_="check", schema="app")
    op.drop_constraint(op.f("ck_sessao_analise_lado"), "sessao_analise", type_="check", schema="app")
    op.drop_column("sessao_analise", "lado", schema="app")
