"""Ensino: atividades do dojo, metas e pareceres (F06-07b, #117; decisão T5).

- **Atividade:** do dojo, criada por professor ou gestor; cancelar preenche `cancelada_em`.
- **Meta:** por aluno, criada pelo professor com quem ele compartilhou; só a situação muda (`aberta`, `concluida`,
  `cancelada`).
- **Parecer:** `avaliacao` ou `feedback` em texto, com ligação opcional a uma sessão ou análise. Recusa `UPDATE`
  (trigger), e o `senpai_app` só lê e grava.

As três tabelas têm RLS por dojo; o `senpai_app` não apaga em nenhuma. O downgrade para se houver linhas nelas:
apagá-las antes exige aprovação.

Revision ID: 8b2d4f6e1a93
Revises: 3c5e8f0a7b21
Create Date: 2026-12-15 23:00:00+00:00

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "8b2d4f6e1a93"
down_revision: str | Sequence[str] | None = "3c5e8f0a7b21"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"
PAPEL_APP = "senpai_app"
_DOJO_ATUAL = "(SELECT app.dojo_atual())"
TABELAS = ("atividade", "meta", "parecer")

_TITULO = "length(titulo) BETWEEN 1 AND 200"
_DESCRICAO = "descricao IS NULL OR length(descricao) BETWEEN 1 AND 4000"


def _checks(tabela: str, checks: dict[str, str]) -> list[sa.CheckConstraint]:
    return [sa.CheckConstraint(condicao, name=op.f(f"ck_{tabela}_{nome}")) for nome, condicao in checks.items()]


def _fks(tabela: str, colunas: dict[str, str]) -> list[sa.ForeignKeyConstraint]:
    return [
        sa.ForeignKeyConstraint([coluna], [alvo], name=op.f(f"fk_{tabela}_{coluna}"))
        for coluna, alvo in colunas.items()
    ]


def _id() -> sa.Column:  # type: ignore[type-arg]
    return sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False)


def _criada_em() -> sa.Column:  # type: ignore[type-arg]
    return sa.Column("criada_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "atividade",
        _id(),
        sa.Column("dojo_id", sa.Uuid(), nullable=False),
        sa.Column("criada_por", sa.Uuid(), nullable=False),
        sa.Column("titulo", sa.Text(), nullable=False),
        sa.Column("descricao", sa.Text(), nullable=True),
        sa.Column("data", sa.Date(), nullable=True),
        _criada_em(),
        sa.Column("cancelada_em", sa.DateTime(timezone=True), nullable=True),
        *_checks(
            "atividade",
            {
                "titulo": _TITULO,
                "descricao": _DESCRICAO,
                "periodo": "cancelada_em IS NULL OR cancelada_em >= criada_em",
            },
        ),
        *_fks("atividade", {"criada_por": "app.usuario.id", "dojo_id": "app.dojo.id"}),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_atividade")),
        schema=APP,
    )
    op.create_table(
        "meta",
        _id(),
        sa.Column("dojo_id", sa.Uuid(), nullable=False),
        sa.Column("kendoca_id", sa.Uuid(), nullable=False),
        sa.Column("professor_id", sa.Uuid(), nullable=False),
        sa.Column("titulo", sa.Text(), nullable=False),
        sa.Column("descricao", sa.Text(), nullable=True),
        sa.Column("prazo", sa.Date(), nullable=True),
        sa.Column("situacao", sa.Text(), server_default=sa.text("'aberta'"), nullable=False),
        _criada_em(),
        sa.Column("encerrada_em", sa.DateTime(timezone=True), nullable=True),
        *_checks(
            "meta",
            {
                "situacao": "situacao IN ('aberta', 'concluida', 'cancelada')",
                "titulo": _TITULO,
                "descricao": _DESCRICAO,
                "autor": "kendoca_id <> professor_id",
                "encerramento": "(situacao = 'aberta') = (encerrada_em IS NULL)",
                "periodo": "encerrada_em IS NULL OR encerrada_em >= criada_em",
            },
        ),
        *_fks(
            "meta",
            {"dojo_id": "app.dojo.id", "kendoca_id": "app.usuario.id", "professor_id": "app.usuario.id"},
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_meta")),
        schema=APP,
    )
    op.create_table(
        "parecer",
        _id(),
        sa.Column("dojo_id", sa.Uuid(), nullable=False),
        sa.Column("kendoca_id", sa.Uuid(), nullable=False),
        sa.Column("autor_id", sa.Uuid(), nullable=False),
        sa.Column("tipo", sa.Text(), nullable=False),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column("sessao_id", sa.Uuid(), nullable=True),
        sa.Column("analise_id", sa.Uuid(), nullable=True),
        _criada_em(),
        *_checks(
            "parecer",
            {
                "tipo": "tipo IN ('avaliacao', 'feedback')",
                "texto": "length(texto) BETWEEN 1 AND 4000",
                "autor": "kendoca_id <> autor_id",
                "ligacao": "num_nonnulls(sessao_id, analise_id) <= 1",
            },
        ),
        *_fks(
            "parecer",
            {
                "analise_id": "app.analise.id",
                "autor_id": "app.usuario.id",
                "dojo_id": "app.dojo.id",
                "kendoca_id": "app.usuario.id",
                "sessao_id": "app.sessao_analise.id",
            },
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_parecer")),
        schema=APP,
    )
    op.create_index(op.f("ix_atividade_dojo_id"), "atividade", ["dojo_id"], unique=False, schema=APP)
    for tabela in ("meta", "parecer"):
        op.create_index(op.f(f"ix_{tabela}_dojo_id"), tabela, ["dojo_id"], unique=False, schema=APP)
        op.create_index(op.f(f"ix_{tabela}_kendoca_id"), tabela, ["kendoca_id"], unique=False, schema=APP)

    for tabela in TABELAS:
        op.execute(f"ALTER TABLE app.{tabela} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {tabela}_dojo ON app.{tabela} "
            f"USING (dojo_id = {_DOJO_ATUAL}) WITH CHECK (dojo_id = {_DOJO_ATUAL})"
        )
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON app.atividade, app.meta TO {PAPEL_APP}")
    op.execute(f"GRANT SELECT, INSERT ON app.parecer TO {PAPEL_APP}")
    op.execute(
        "CREATE TRIGGER recusa_update_parecer BEFORE UPDATE ON app.parecer "
        "FOR EACH ROW EXECUTE FUNCTION app.recusa_alteracao()"
    )


def downgrade() -> None:
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM app.atividade) OR EXISTS (SELECT 1 FROM app.meta) "
        "OR EXISTS (SELECT 1 FROM app.parecer) THEN RAISE EXCEPTION "
        "'há atividades, metas ou pareceres: apague-os antes, com aprovação (F06-07b, T5)'; END IF; END $$"
    )
    op.execute("DROP TRIGGER recusa_update_parecer ON app.parecer")
    for tabela in reversed(TABELAS):
        op.execute(f"DROP POLICY {tabela}_dojo ON app.{tabela}")
    for tabela in ("parecer", "meta"):
        op.drop_index(op.f(f"ix_{tabela}_kendoca_id"), table_name=tabela, schema=APP)
        op.drop_index(op.f(f"ix_{tabela}_dojo_id"), table_name=tabela, schema=APP)
        op.drop_table(tabela, schema=APP)
    op.drop_index(op.f("ix_atividade_dojo_id"), table_name="atividade", schema=APP)
    op.drop_table("atividade", schema=APP)
