"""Laboratório de IA: lutadores marcados e golpes sugeridos (F09 entrega 3, #310; decisões LO1 a LO4 e LO7).

- **`lab_acompanhamento`:** um por extração, com as marcas da pessoa e até onde os lutadores foram seguidos.
- **`lab_trilha`:** por pedaço das poses, o número da pessoa que é cada lutador em cada quadro. Sem pontos do corpo.
- **`lab_sugestao`:** os golpes que as regras acharam. Refazer marca as antigas como substituídas.
- **RLS e permissões:** só o administrador da plataforma lê e grava. O `senpai_app` não apaga linhas, e de uma sugestão
  só muda a data em que foi substituída. Nenhuma tabela que já existe muda.

O downgrade para se houver marcas: apagá-las antes exige aprovação.

Revision ID: d8b3f6a05c27
Revises: c5a9e2f47b16
Create Date: 2026-12-29 15:00:00+00:00

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d8b3f6a05c27"
down_revision: str | Sequence[str] | None = "c5a9e2f47b16"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"
PAPEL_APP = "senpai_app"
_ADMIN = "EXISTS (SELECT 1 FROM app.administrador_plataforma AS a WHERE a.usuario_id = (SELECT app.usuario_atual()))"
# Tabela -> colunas que a API pode alterar.
_ALTERAVEIS = {
    "lab_acompanhamento": "trechos, sugestoes_em, atualizado_em",
    "lab_trilha": "quadros",
    "lab_sugestao": "substituida_em",
}


def _json(nome: str, padrao: str | None = None) -> sa.Column[object]:
    servidor = None if padrao is None else sa.text(padrao)
    return sa.Column(nome, postgresql.JSONB(astext_type=sa.Text()), server_default=servidor, nullable=False)


def _extracao(tabela: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(["extracao_id"], ["app.lab_extracao.id"], name=op.f(f"fk_{tabela}_extracao_id"))


def upgrade() -> None:
    op.create_table(
        "lab_acompanhamento",
        sa.Column("extracao_id", sa.Uuid(), nullable=False),
        _json("trechos"),
        sa.Column("sugestoes_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("atualizado_em", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("jsonb_typeof(trechos) = 'array'", name=op.f("ck_lab_acompanhamento_trechos")),
        _extracao("lab_acompanhamento"),
        sa.PrimaryKeyConstraint("extracao_id", name=op.f("pk_lab_acompanhamento")),
        schema=APP,
    )
    op.create_table(
        "lab_trilha",
        sa.Column("extracao_id", sa.Uuid(), nullable=False),
        sa.Column("pedaco", sa.Integer(), nullable=False),
        _json("quadros"),
        sa.CheckConstraint("jsonb_typeof(quadros) = 'array'", name=op.f("ck_lab_trilha_quadros")),
        _extracao("lab_trilha"),
        sa.PrimaryKeyConstraint("extracao_id", "pedaco", name=op.f("pk_lab_trilha")),
        schema=APP,
    )
    op.create_table(
        "lab_sugestao",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("extracao_id", sa.Uuid(), nullable=False),
        sa.Column("lutador", sa.Integer(), nullable=False),
        sa.Column("inicio_ms", sa.Double(), nullable=False),
        sa.Column("impacto_ms", sa.Double(), nullable=False),
        sa.Column("fim_ms", sa.Double(), nullable=False),
        sa.Column("tecnica", sa.Text(), nullable=True),
        _json("motivos", "'[]'::jsonb"),
        sa.Column("regras", sa.Text(), nullable=False),
        sa.Column("criada_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("substituida_em", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("lutador IN (1, 2)", name=op.f("ck_lab_sugestao_lutador")),
        sa.CheckConstraint("tecnica IN ('MEN', 'KOTE', 'DO', 'TSUKI')", name=op.f("ck_lab_sugestao_tecnica")),
        sa.CheckConstraint(
            "inicio_ms <= impacto_ms AND impacto_ms <= fim_ms", name=op.f("ck_lab_sugestao_instantes")
        ),
        sa.CheckConstraint("jsonb_typeof(motivos) = 'array'", name=op.f("ck_lab_sugestao_motivos")),
        _extracao("lab_sugestao"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_sugestao")),
        schema=APP,
    )
    op.create_index(op.f("ix_lab_sugestao_extracao_id"), "lab_sugestao", ["extracao_id"], unique=False, schema=APP)
    for tabela, colunas in _ALTERAVEIS.items():
        op.execute(f"ALTER TABLE app.{tabela} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY {tabela}_admin ON app.{tabela} USING ({_ADMIN}) WITH CHECK ({_ADMIN})")
        op.execute(f"GRANT SELECT, INSERT ON app.{tabela} TO {PAPEL_APP}")
        op.execute(f"GRANT UPDATE ({colunas}) ON app.{tabela} TO {PAPEL_APP}")


def downgrade() -> None:
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM app.lab_acompanhamento) THEN RAISE EXCEPTION "
        "'há lutadores marcados no laboratório: apague-os antes, com aprovação (F09, #310)'; "
        "END IF; END $$"
    )
    for tabela in reversed(_ALTERAVEIS):
        op.drop_table(tabela, schema=APP)
