"""Vídeos e keypoints no armazenamento de objetos (F06-05, #112; decisões R3, R4, R8 e R9).

- **Vídeo:** ganha `situacao` (`pendente`, `disponivel`, `descartado` ou `expirado`), `tamanho_bytes`, `tipo_midia`
  (MP4 ou WebM) e `enviado_em`. O arquivo (`storage_ref`) só existe com o vídeo disponível.
- **Keypoints** (`pose_ref`): chegam antes da análise. Ganham `sessao_id` (obrigatório), `video_id` e
  `modelo_sha256`; `analise_id` deixa de ser obrigatório.

As colunas obrigatórias entram sem valor padrão: a revisão para se `video` ou `pose_ref` já tiverem linhas (na
F06-04 as duas estavam vazias). O downgrade também para se houver linhas, porque apagaria colunas com dados:
apagar os vídeos e keypoints antes exige aprovação.

Revision ID: 6a273a868f7c
Revises: 57a81cceaa61
Create Date: 2026-12-15 17:00:00+00:00

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "6a273a868f7c"
down_revision: str | Sequence[str] | None = "57a81cceaa61"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"

_CHECKS_VIDEO = {
    "ck_video_situacao": "situacao IN ('pendente', 'disponivel', 'descartado', 'expirado')",
    "ck_video_tipo_midia": "tipo_midia IN ('video/mp4', 'video/webm')",
    "ck_video_tamanho": "tamanho_bytes > 0",
    "ck_video_arquivo_disponivel": "(situacao = 'disponivel') = (storage_ref IS NOT NULL)",
    "ck_video_enviado": "situacao <> 'disponivel' OR enviado_em IS NOT NULL",
    "ck_video_descarte": "(situacao = 'descartado') = (descartado_em IS NOT NULL)",
}


def _parar_se_houver_linhas(quando: str) -> None:
    op.execute(
        "DO $$ BEGIN "
        "IF EXISTS (SELECT 1 FROM app.video) OR EXISTS (SELECT 1 FROM app.pose_ref) THEN "
        f"RAISE EXCEPTION 'app.video ou app.pose_ref têm linhas: {quando} (F06-05, R8)'; "
        "END IF; END $$"
    )


def upgrade() -> None:
    _parar_se_houver_linhas("a revisão exige as tabelas vazias")

    op.add_column("video", sa.Column("tamanho_bytes", sa.BigInteger(), nullable=False), schema=APP)
    op.add_column("video", sa.Column("tipo_midia", sa.Text(), nullable=False), schema=APP)
    op.add_column(
        "video", sa.Column("situacao", sa.Text(), server_default=sa.text("'pendente'"), nullable=False), schema=APP
    )
    op.add_column("video", sa.Column("enviado_em", sa.DateTime(timezone=True), nullable=True), schema=APP)
    for nome, condicao in _CHECKS_VIDEO.items():
        op.create_check_constraint(op.f(nome), "video", condicao, schema=APP)

    op.add_column("pose_ref", sa.Column("sessao_id", sa.Uuid(), nullable=False), schema=APP)
    op.add_column("pose_ref", sa.Column("video_id", sa.Uuid(), nullable=True), schema=APP)
    op.add_column("pose_ref", sa.Column("modelo_sha256", sa.Text(), nullable=False), schema=APP)
    op.alter_column("pose_ref", "analise_id", existing_type=sa.Uuid(), nullable=True, schema=APP)
    op.create_foreign_key(
        op.f("fk_pose_ref_sessao_id"),
        "pose_ref",
        "sessao_analise",
        ["sessao_id"],
        ["id"],
        source_schema=APP,
        referent_schema=APP,
    )
    op.create_foreign_key(
        op.f("fk_pose_ref_video_id"), "pose_ref", "video", ["video_id"], ["id"], source_schema=APP, referent_schema=APP
    )
    op.create_index(op.f("ix_pose_ref_sessao_id"), "pose_ref", ["sessao_id"], unique=False, schema=APP)
    op.create_index(op.f("ix_pose_ref_video_id"), "pose_ref", ["video_id"], unique=False, schema=APP)
    op.create_check_constraint(
        op.f("ck_pose_ref_modelo_sha256_hex"), "pose_ref", "modelo_sha256 ~ '^[0-9a-f]{64}$'", schema=APP
    )


def downgrade() -> None:
    _parar_se_houver_linhas("apague os vídeos e keypoints antes, com aprovação")

    op.drop_constraint(op.f("ck_pose_ref_modelo_sha256_hex"), "pose_ref", schema=APP, type_="check")
    op.drop_index(op.f("ix_pose_ref_video_id"), table_name="pose_ref", schema=APP)
    op.drop_index(op.f("ix_pose_ref_sessao_id"), table_name="pose_ref", schema=APP)
    op.drop_constraint(op.f("fk_pose_ref_video_id"), "pose_ref", schema=APP, type_="foreignkey")
    op.drop_constraint(op.f("fk_pose_ref_sessao_id"), "pose_ref", schema=APP, type_="foreignkey")
    op.alter_column("pose_ref", "analise_id", existing_type=sa.Uuid(), nullable=False, schema=APP)
    op.drop_column("pose_ref", "modelo_sha256", schema=APP)
    op.drop_column("pose_ref", "video_id", schema=APP)
    op.drop_column("pose_ref", "sessao_id", schema=APP)

    for nome in reversed(_CHECKS_VIDEO):
        op.drop_constraint(op.f(nome), "video", schema=APP, type_="check")
    op.drop_column("video", "enviado_em", schema=APP)
    op.drop_column("video", "situacao", schema=APP)
    op.drop_column("video", "tipo_midia", schema=APP)
    op.drop_column("video", "tamanho_bytes", schema=APP)
