"""Laboratório de IA: Fila de Curadoria (F09 entrega 3, 3b-1, #322; decisões LO5 a LO9, LS e LT).

- **`lab_resposta`:** o que a pessoa respondeu sobre um golpe, com o Dan do momento. O golpe é de um vídeo do
  laboratório (`extracao_id`) ou da análise de um usuário (`evento_id`, ainda sem uso). Corrigir cria outra linha.
- **`lab_assistido`:** quem assistiu a um vídeo inteiro à procura dos golpes que o sistema não viu (LS13, ainda sem uso).
- **RLS e permissões:** só o administrador da plataforma lê e grava. O `senpai_app` não altera nem apaga linhas, e o
  gatilho recusa a alteração a qualquer papel. Apagar o evento de um usuário apaga as respostas sobre ele (LT9).

Nenhuma tabela que já existe muda. O downgrade para se houver respostas: apagá-las antes exige aprovação.

Revision ID: b6d2f9c4a718
Revises: e7c1a94b2d60
Create Date: 2026-12-31 23:30:00+00:00

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b6d2f9c4a718"
down_revision: str | Sequence[str] | None = "e7c1a94b2d60"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"
PAPEL_APP = "senpai_app"
_ADMIN = "EXISTS (SELECT 1 FROM app.administrador_plataforma AS a WHERE a.usuario_id = (SELECT app.usuario_atual()))"
_TABELAS = ("lab_resposta", "lab_assistido")


def _comuns() -> list[sa.Column[object]]:
    return [
        sa.Column("revisor_id", sa.Uuid(), nullable=False),
        sa.Column("graduacao", sa.Text(), nullable=True),
        sa.Column("criada_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    ]


def _chave(tabela: str, coluna: str, destino: str, apagar: str | None = None) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint([coluna], [f"app.{destino}.id"], name=op.f(f"fk_{tabela}_{coluna}"), ondelete=apagar)


def upgrade() -> None:
    op.create_table(
        "lab_resposta",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("extracao_id", sa.Uuid(), nullable=True),
        sa.Column("sugestao_id", sa.Uuid(), nullable=True),
        sa.Column("evento_id", sa.Uuid(), nullable=True),
        sa.Column("impacto_ms", sa.Double(), nullable=False),
        sa.Column("lutador_sugerido", sa.Integer(), nullable=True),
        sa.Column("resposta", sa.Text(), nullable=False),
        sa.Column("lutador", sa.Integer(), nullable=True),
        sa.Column("tecnica", sa.Text(), nullable=True),
        sa.Column("substitui_id", sa.Uuid(), nullable=True),
        *_comuns(),
        sa.CheckConstraint("num_nonnulls(extracao_id, evento_id) = 1", name=op.f("ck_lab_resposta_origem")),
        sa.CheckConstraint(
            "sugestao_id IS NULL OR (extracao_id IS NOT NULL AND lutador_sugerido IS NOT NULL)",
            name=op.f("ck_lab_resposta_sugestao"),
        ),
        sa.CheckConstraint("lutador_sugerido IN (1, 2)", name=op.f("ck_lab_resposta_lutador_sugerido")),
        sa.CheckConstraint(
            "resposta IN ('ippon', 'invalido', 'nao-golpe', 'descartar')", name=op.f("ck_lab_resposta_resposta")
        ),
        sa.CheckConstraint("lutador IN (1, 2)", name=op.f("ck_lab_resposta_lutador")),
        sa.CheckConstraint(
            "(resposta IN ('ippon', 'invalido')) = (lutador IS NOT NULL)", name=op.f("ck_lab_resposta_quem_golpeou")
        ),
        sa.CheckConstraint("tecnica IN ('MEN', 'KOTE', 'DO', 'TSUKI')", name=op.f("ck_lab_resposta_tecnica")),
        sa.CheckConstraint(
            "tecnica IS NULL OR lutador IS NOT NULL", name=op.f("ck_lab_resposta_tecnica_so_em_golpe")
        ),
        sa.CheckConstraint("substitui_id <> id", name=op.f("ck_lab_resposta_nao_substitui_a_si")),
        _chave("lab_resposta", "extracao_id", "lab_extracao"),
        _chave("lab_resposta", "sugestao_id", "lab_sugestao"),
        _chave("lab_resposta", "evento_id", "evento", "CASCADE"),
        _chave("lab_resposta", "revisor_id", "usuario"),
        _chave("lab_resposta", "substitui_id", "lab_resposta"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_resposta")),
        sa.UniqueConstraint("substitui_id", name=op.f("uq_lab_resposta_substitui_id")),
        schema=APP,
    )
    for coluna in ("extracao_id", "sugestao_id", "evento_id"):
        op.create_index(op.f(f"ix_lab_resposta_{coluna}"), "lab_resposta", [coluna], unique=False, schema=APP)
    op.create_table(
        "lab_assistido",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("extracao_id", sa.Uuid(), nullable=False),
        *_comuns(),
        _chave("lab_assistido", "extracao_id", "lab_extracao"),
        _chave("lab_assistido", "revisor_id", "usuario"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_assistido")),
        schema=APP,
    )
    op.create_index(op.f("ix_lab_assistido_extracao_id"), "lab_assistido", ["extracao_id"], unique=False, schema=APP)
    for tabela in _TABELAS:
        op.execute(f"ALTER TABLE app.{tabela} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY {tabela}_admin ON app.{tabela} USING ({_ADMIN}) WITH CHECK ({_ADMIN})")
        op.execute(f"GRANT SELECT, INSERT ON app.{tabela} TO {PAPEL_APP}")
        op.execute(
            f"CREATE TRIGGER recusa_update_{tabela} BEFORE UPDATE ON app.{tabela} "
            "FOR EACH ROW EXECUTE FUNCTION app.recusa_alteracao()"
        )


def downgrade() -> None:
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM app.lab_resposta) OR EXISTS (SELECT 1 FROM app.lab_assistido) THEN "
        "RAISE EXCEPTION 'há respostas da curadoria no laboratório: apague-as antes, com aprovação (F09, #322)'; "
        "END IF; END $$"
    )
    for tabela in reversed(_TABELAS):
        op.drop_table(tabela, schema=APP)
