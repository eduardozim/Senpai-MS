"""Laboratório de IA: extração das poses e vídeo que "não serve" (F09-03, #299; decisões LE4 a LE10).

- **`lab_extracao`:** uma linha por tentativa de extrair as poses de um vídeo, com as medidas e o SHA-256 de cada
  pedaço. As poses ficam no armazenamento, cifradas. No máximo uma extração aberta ou concluída por vídeo.
- **RLS e permissões:** só o administrador da plataforma lê e grava. O `senpai_app` não apaga linhas nem troca o vídeo
  de uma extração.
- **`lab_video`:** ganha a marca de que o vídeo não serve, com o motivo; ela pode ser desfeita.

O downgrade para se houver extrações ou vídeos marcados: apagá-los antes exige aprovação.

Revision ID: a7d4e1c95b36
Revises: f1c8a47d3e90
Create Date: 2026-12-28 18:00:00+00:00

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a7d4e1c95b36"
down_revision: str | Sequence[str] | None = "f1c8a47d3e90"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"
PAPEL_APP = "senpai_app"
_ADMIN = "EXISTS (SELECT 1 FROM app.administrador_plataforma AS a WHERE a.usuario_id = (SELECT app.usuario_atual()))"
_ALTERAVEIS = (
    "situacao, recusa, pedacos_sha256, bytes, estado, modelo_sha256, execucao, quadros, quadros_com_pessoa, "
    "quadros_com_duas, inicio_ms, fim_ms, maior_intervalo_ms, atualizada_em, encerrada_em"
)
_MARCA = "nao_serve_motivo, nao_serve_em, nao_serve_por"


def _contador(nome: str, tipo: sa.types.TypeEngine[int]) -> sa.Column[int]:
    return sa.Column(nome, tipo, server_default=sa.text("0"), nullable=False)


def upgrade() -> None:
    op.add_column("lab_video", sa.Column("nao_serve_motivo", sa.Text(), nullable=True), schema=APP)
    op.add_column("lab_video", sa.Column("nao_serve_em", sa.DateTime(timezone=True), nullable=True), schema=APP)
    op.add_column("lab_video", sa.Column("nao_serve_por", sa.Uuid(), nullable=True), schema=APP)
    op.create_foreign_key(
        op.f("fk_lab_video_nao_serve_por"),
        "lab_video",
        "usuario",
        ["nao_serve_por"],
        ["id"],
        source_schema=APP,
        referent_schema=APP,
    )
    op.create_check_constraint(
        op.f("ck_lab_video_nao_serve_motivo"),
        "lab_video",
        "nao_serve_motivo IN ('cortes', 'camera-lenta', 'camera-em-movimento', 'fora-do-quadro', 'outro')",
        schema=APP,
    )
    op.create_check_constraint(
        op.f("ck_lab_video_nao_serve"),
        "lab_video",
        "(nao_serve_em IS NULL) = (nao_serve_por IS NULL) AND (nao_serve_em IS NULL) = (nao_serve_motivo IS NULL)",
        schema=APP,
    )
    op.execute(f"GRANT UPDATE ({_MARCA}) ON app.lab_video TO {PAPEL_APP}")

    op.create_table(
        "lab_extracao",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("video_id", sa.Uuid(), nullable=False),
        sa.Column("situacao", sa.Text(), server_default=sa.text("'aberta'"), nullable=False),
        sa.Column("recusa", sa.Text(), nullable=True),
        sa.Column("duracao_ms", sa.Double(), nullable=True),
        sa.Column(
            "pedacos_sha256",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        _contador("bytes", sa.BigInteger()),
        sa.Column("estado", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("modelo_sha256", sa.Text(), nullable=True),
        sa.Column("execucao", sa.Text(), nullable=True),
        _contador("quadros", sa.Integer()),
        _contador("quadros_com_pessoa", sa.Integer()),
        _contador("quadros_com_duas", sa.Integer()),
        sa.Column("inicio_ms", sa.Double(), nullable=True),
        sa.Column("fim_ms", sa.Double(), nullable=True),
        sa.Column("maior_intervalo_ms", sa.Double(), nullable=True),
        sa.Column("iniciada_por", sa.Uuid(), nullable=False),
        sa.Column("iniciada_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("atualizada_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("encerrada_em", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "situacao IN ('aberta', 'concluida', 'recusada', 'cancelada', 'apagada')",
            name=op.f("ck_lab_extracao_situacao"),
        ),
        sa.CheckConstraint(
            "recusa IN ('arquivo-ilegivel', 'sem-quadros', 'sem-pessoas')", name=op.f("ck_lab_extracao_recusa")
        ),
        sa.CheckConstraint(
            "(situacao = 'recusada') = (recusa IS NOT NULL)", name=op.f("ck_lab_extracao_recusa_com_motivo")
        ),
        sa.CheckConstraint("(situacao = 'aberta') = (encerrada_em IS NULL)", name=op.f("ck_lab_extracao_encerramento")),
        sa.CheckConstraint("situacao <> 'concluida' OR quadros_com_pessoa > 0", name=op.f("ck_lab_extracao_conclusao")),
        sa.CheckConstraint("duracao_ms > 0", name=op.f("ck_lab_extracao_duracao")),
        sa.CheckConstraint("jsonb_typeof(pedacos_sha256) = 'array'", name=op.f("ck_lab_extracao_pedacos")),
        sa.CheckConstraint(
            "bytes >= 0 AND quadros_com_duas >= 0 AND quadros_com_duas <= quadros_com_pessoa "
            "AND quadros_com_pessoa <= quadros",
            name=op.f("ck_lab_extracao_contadores"),
        ),
        sa.CheckConstraint("modelo_sha256 ~ '^[0-9a-f]{64}$'", name=op.f("ck_lab_extracao_modelo_sha256_hex")),
        sa.CheckConstraint("execucao IN ('webgpu', 'cpu')", name=op.f("ck_lab_extracao_execucao")),
        sa.CheckConstraint(
            "(quadros = 0) = (modelo_sha256 IS NULL) AND (quadros = 0) = (execucao IS NULL)",
            name=op.f("ck_lab_extracao_modelo"),
        ),
        sa.ForeignKeyConstraint(["video_id"], ["app.lab_video.id"], name=op.f("fk_lab_extracao_video_id")),
        sa.ForeignKeyConstraint(["iniciada_por"], ["app.usuario.id"], name=op.f("fk_lab_extracao_iniciada_por")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_extracao")),
        schema=APP,
    )
    op.create_index(op.f("ix_lab_extracao_video_id"), "lab_extracao", ["video_id"], unique=False, schema=APP)
    op.create_index(
        "uq_lab_extracao_ativa",
        "lab_extracao",
        ["video_id"],
        unique=True,
        schema=APP,
        postgresql_where=sa.text("situacao IN ('aberta', 'concluida')"),
    )
    op.execute("ALTER TABLE app.lab_extracao ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY lab_extracao_admin ON app.lab_extracao USING ({_ADMIN}) WITH CHECK ({_ADMIN})")
    op.execute(f"GRANT SELECT, INSERT ON app.lab_extracao TO {PAPEL_APP}")
    op.execute(f"GRANT UPDATE ({_ALTERAVEIS}) ON app.lab_extracao TO {PAPEL_APP}")


def downgrade() -> None:
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM app.lab_extracao) "
        "OR EXISTS (SELECT 1 FROM app.lab_video WHERE nao_serve_em IS NOT NULL) THEN RAISE EXCEPTION "
        "'há extrações ou vídeos marcados no laboratório: apague-os antes, com aprovação (F09-03, #299)'; "
        "END IF; END $$"
    )
    op.drop_table("lab_extracao", schema=APP)
    op.drop_constraint(op.f("ck_lab_video_nao_serve"), "lab_video", schema=APP, type_="check")
    for coluna in ("nao_serve_por", "nao_serve_em", "nao_serve_motivo"):
        op.drop_column("lab_video", coluna, schema=APP)
