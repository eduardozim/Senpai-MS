"""Laboratório de IA: quais sugestões de golpe são prováveis (F09, #334; LX3 e LX4).

- **`lab_sugestao.provavel`:** o que o filtro do laboratório achou; nulo enquanto a sugestão não foi avaliada, como as
  que já existem. A API preenche ao abrir a revisão, e por isso pode alterar só esta coluna a mais.

O downgrade apaga só a coluna: o resultado é recalculável, e as respostas ficam.

Revision ID: c3e8a1f57b24
Revises: b6d2f9c4a718
Create Date: 2027-01-01 20:00:00+00:00

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c3e8a1f57b24"
down_revision: str | Sequence[str] | None = "b6d2f9c4a718"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"


def upgrade() -> None:
    op.add_column("lab_sugestao", sa.Column("provavel", sa.Boolean(), nullable=True), schema=APP)
    op.execute("GRANT UPDATE (provavel) ON app.lab_sugestao TO senpai_app")


def downgrade() -> None:
    op.drop_column("lab_sugestao", "provavel", schema=APP)
