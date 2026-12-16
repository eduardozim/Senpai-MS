"""Compartilhamento e revisão humana (F06-07a, #116; decisões T1 a T3).

- **Compartilhamento** (T1 e T2): tabela `compartilhamento`, com RLS por dojo como o resto do conteúdo. O `senpai_app`
  lê, grava e altera (a revogação preenche `revogado_em`); não apaga. Um só compartilhamento vigente por titular,
  destinatário e dojo.
- **Revisão** (T3): `revisao` ganha `veredito` (só quando o revisor discorda) e `graduacao_revisor` (a graduação no
  momento da revisão, ADR 0003), com as decisões `confirma`, `discorda` e `falso_positivo`. Passa a recusar `UPDATE`,
  como a `avaliacao`, e o `senpai_app` perde o `UPDATE` nela.

A revisão para se `revisao` já tiver linhas: até aqui a API não grava revisões, e as regras novas não valeriam para
elas. O downgrade para se houver compartilhamentos ou revisões: apagá-los antes exige aprovação.

Revision ID: 3c5e8f0a7b21
Revises: 1dbbb6926ea1
Create Date: 2026-12-15 22:00:00+00:00

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "3c5e8f0a7b21"
down_revision: str | Sequence[str] | None = "1dbbb6926ea1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"
PAPEL_APP = "senpai_app"
_DOJO_ATUAL = "(SELECT app.dojo_atual())"

_CHECKS_REVISAO = {
    "decisao": "decisao IN ('confirma', 'discorda', 'falso_positivo')",
    "veredito": "veredito IN ('VALIDO', 'INVALIDO', 'INCONCLUSIVO')",
    "veredito_discorda": "(decisao = 'discorda') = (veredito IS NOT NULL)",
    "notas": "notas IS NULL OR length(notas) BETWEEN 1 AND 2000",
}


def _parar(condicao: str, mensagem: str) -> None:
    op.execute(f"DO $$ BEGIN IF {condicao} THEN RAISE EXCEPTION '{mensagem} (F06-07a, T3)'; END IF; END $$")


def upgrade() -> None:
    _parar("EXISTS (SELECT 1 FROM app.revisao)", "app.revisao tem linhas: a revisão exige a tabela vazia")

    op.create_table(
        "compartilhamento",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("dojo_id", sa.Uuid(), nullable=False),
        sa.Column("titular_id", sa.Uuid(), nullable=False),
        sa.Column("destinatario_id", sa.Uuid(), nullable=False),
        sa.Column("videos", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("concedido_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("revogado_em", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("titular_id <> destinatario_id", name=op.f("ck_compartilhamento_destinatario")),
        sa.CheckConstraint(
            "revogado_em IS NULL OR revogado_em >= concedido_em", name=op.f("ck_compartilhamento_periodo")
        ),
        sa.ForeignKeyConstraint(
            ["destinatario_id"], ["app.usuario.id"], name=op.f("fk_compartilhamento_destinatario_id")
        ),
        sa.ForeignKeyConstraint(["dojo_id"], ["app.dojo.id"], name=op.f("fk_compartilhamento_dojo_id")),
        sa.ForeignKeyConstraint(["titular_id"], ["app.usuario.id"], name=op.f("fk_compartilhamento_titular_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_compartilhamento")),
        schema=APP,
    )
    for coluna in ("dojo_id", "titular_id", "destinatario_id"):
        op.create_index(op.f(f"ix_compartilhamento_{coluna}"), "compartilhamento", [coluna], unique=False, schema=APP)
    op.create_index(
        "uq_compartilhamento_vigente",
        "compartilhamento",
        ["titular_id", "destinatario_id", "dojo_id"],
        unique=True,
        schema=APP,
        postgresql_where=sa.text("revogado_em IS NULL"),
    )
    op.execute("ALTER TABLE app.compartilhamento ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY compartilhamento_dojo ON app.compartilhamento "
        f"USING (dojo_id = {_DOJO_ATUAL}) WITH CHECK (dojo_id = {_DOJO_ATUAL})"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON app.compartilhamento TO {PAPEL_APP}")

    op.add_column("revisao", sa.Column("veredito", sa.Text(), nullable=True), schema=APP)
    op.add_column("revisao", sa.Column("graduacao_revisor", sa.Text(), nullable=True), schema=APP)
    for nome, condicao in _CHECKS_REVISAO.items():
        op.create_check_constraint(op.f(f"ck_revisao_{nome}"), "revisao", condicao, schema=APP)
    op.execute(
        "CREATE TRIGGER recusa_update_revisao BEFORE UPDATE ON app.revisao "
        "FOR EACH ROW EXECUTE FUNCTION app.recusa_alteracao()"
    )
    op.execute(f"REVOKE UPDATE ON app.revisao FROM {PAPEL_APP}")


def downgrade() -> None:
    _parar(
        "EXISTS (SELECT 1 FROM app.compartilhamento) OR EXISTS (SELECT 1 FROM app.revisao)",
        "há compartilhamentos ou revisões: apague-os antes, com aprovação",
    )

    op.execute(f"GRANT UPDATE ON app.revisao TO {PAPEL_APP}")
    op.execute("DROP TRIGGER recusa_update_revisao ON app.revisao")
    for nome in reversed(_CHECKS_REVISAO):
        op.drop_constraint(op.f(f"ck_revisao_{nome}"), "revisao", schema=APP, type_="check")
    op.drop_column("revisao", "graduacao_revisor", schema=APP)
    op.drop_column("revisao", "veredito", schema=APP)

    op.execute("DROP POLICY compartilhamento_dojo ON app.compartilhamento")
    op.drop_index("uq_compartilhamento_vigente", table_name="compartilhamento", schema=APP)
    for coluna in ("destinatario_id", "titular_id", "dojo_id"):
        op.drop_index(op.f(f"ix_compartilhamento_{coluna}"), table_name="compartilhamento", schema=APP)
    op.drop_table("compartilhamento", schema=APP)
