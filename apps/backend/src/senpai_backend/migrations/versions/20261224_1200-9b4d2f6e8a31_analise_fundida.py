"""Análise fundida dos ângulos da luta (F08-05a, #219; decisões F1 a F7).

- **Restrição:** `ck_analise_esquema` passa a aceitar `fused-match-analysis.v1`. A análise fundida não tem vídeo nem
  pose próprios (`video_id` e `pose_id` nulos): as câmeras usadas ficam no documento.
- A tarefa da fusão é uma tarefa `analise` com `parametros.fundida`; as restrições de `tarefa` não mudam.
- **Downgrade:** recusa enquanto houver análise fundida ou tarefa de fusão; apagá-las exige aprovação própria.

Revision ID: 9b4d2f6e8a31
Revises: 7f3a9c2e5b18
Create Date: 2026-12-24 12:00:00+00:00

"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "9b4d2f6e8a31"
down_revision: str | Sequence[str] | None = "7f3a9c2e5b18"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"
_ANTES = "esquema IN ('match-analysis.v1', 'training-analysis.v1')"
_DEPOIS = "esquema IN ('match-analysis.v1', 'training-analysis.v1', 'fused-match-analysis.v1')"


def upgrade() -> None:
    op.drop_constraint(op.f("ck_analise_esquema"), "analise", schema=APP, type_="check")
    op.create_check_constraint(op.f("ck_analise_esquema"), "analise", _DEPOIS, schema=APP)


def downgrade() -> None:
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM app.analise WHERE esquema = 'fused-match-analysis.v1') "
        "OR EXISTS (SELECT 1 FROM app.tarefa WHERE tipo = 'analise' AND parametros ? 'fundida') THEN RAISE EXCEPTION "
        "'há análises fundidas ou tarefas de fusão: apague-as antes, com aprovação (F08-05a, #219)'; "
        "END IF; END $$"
    )
    op.drop_constraint(op.f("ck_analise_esquema"), "analise", schema=APP, type_="check")
    op.create_check_constraint(op.f("ck_analise_esquema"), "analise", _ANTES, schema=APP)
