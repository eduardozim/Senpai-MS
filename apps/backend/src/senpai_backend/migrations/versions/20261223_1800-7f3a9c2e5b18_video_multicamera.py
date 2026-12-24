"""Sessão com vários vídeos (F08-03, #211).

- **Colunas:**
  - `app.video.deslocamento_ms`: o ajuste de sincronia do vídeo na sessão, em ms (II4). Padrão 0, entre −600.000 e
    600.000 (`ck_video_deslocamento`). Os vídeos que já existem ficam com 0.
  - `app.video.gravado_em`: a data e a hora da gravação, se o navegador a tiver lido do arquivo; o servidor não a
    confere. Nula nos vídeos que já existem.
- O limite de vídeos por sessão (4; o treino tinha 1 até a #213) fica no serviço, com a sessão travada, e não no banco.
- O `senpai_app` já tem UPDATE em `app.video` (F05); não há GRANT novo.
- **Downgrade:** apaga as duas colunas e a restrição; os deslocamentos e as datas de gravação se perdem.

Revision ID: 7f3a9c2e5b18
Revises: 5d8e2b7c4a19
Create Date: 2026-12-23 18:00:00+00:00

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "7f3a9c2e5b18"
down_revision: str | Sequence[str] | None = "5d8e2b7c4a19"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "video",
        sa.Column("deslocamento_ms", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        schema="app",
    )
    op.add_column("video", sa.Column("gravado_em", sa.DateTime(timezone=True), nullable=True), schema="app")
    op.create_check_constraint(
        op.f("ck_video_deslocamento"), "video", "deslocamento_ms BETWEEN -600000 AND 600000", schema="app"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_video_deslocamento"), "video", type_="check", schema="app")
    op.drop_column("video", "gravado_em", schema="app")
    op.drop_column("video", "deslocamento_ms", schema="app")
