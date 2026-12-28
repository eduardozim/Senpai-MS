"""Perfis de acesso e permissões configuráveis (#281, etapa 4b; decisões PC1 a PC12).

- **`perfil_acesso`** e **`perfil_permissao`:** os perfis do sistema, Sensei e Gestor, com todas as permissões ligadas.
  Nada muda até o administrador desligar alguma. As tabelas já servem aos perfis criados na etapa 4c.
- **RLS:** todos leem, porque a regra vale em cada pedido; só o administrador da plataforma altera. O `senpai_app` só
  muda `ligada` e `alterada_em`: não cria, não apaga nem renomeia.

Não altera tabelas existentes. O downgrade recusa enquanto houver permissão desligada: voltar ao código anterior
devolveria, sem aviso, um acesso que o administrador tirou.

Revision ID: d3a9f6b27c14
Revises: c4e8b2d95f17
Create Date: 2026-12-28 01:00:00+00:00

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d3a9f6b27c14"
down_revision: str | Sequence[str] | None = "c4e8b2d95f17"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"
PAPEL_APP = "senpai_app"
_ADMIN = "EXISTS (SELECT 1 FROM app.administrador_plataforma AS a WHERE a.usuario_id = app.usuario_atual())"

_COMUNS = ("convidar", "criar_atividades", "ver_analises", "ver_membros")
_PERFIS = (
    ("00000000-0000-4000-8000-000000000011", "Sensei", "professor", (*_COMUNS, "escrever_metas", "revisar_golpes")),
    (
        "00000000-0000-4000-8000-000000000012",
        "Gestor",
        "gestor",
        (*_COMUNS, "gerir_membros", "renomear_dojo", "ver_email"),
    ),
)
_PERMISSOES = (
    "'convidar', 'criar_atividades', 'escrever_metas', 'gerir_membros', 'renomear_dojo', 'revisar_golpes', "
    "'ver_analises', 'ver_email', 'ver_membros'"
)


def upgrade() -> None:
    op.create_table(
        "perfil_acesso",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("nome", sa.Text(), nullable=False),
        sa.Column("papel_base", sa.Text(), nullable=False),
        sa.Column("sistema", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("arquivado_em", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("papel_base IN ('gestor', 'professor')", name=op.f("ck_perfil_acesso_papel_base")),
        sa.CheckConstraint("length(nome) BETWEEN 1 AND 60", name=op.f("ck_perfil_acesso_nome")),
        sa.CheckConstraint("NOT (sistema AND arquivado_em IS NOT NULL)", name=op.f("ck_perfil_acesso_sistema")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_perfil_acesso")),
        schema=APP,
    )
    op.create_index(
        "uq_perfil_acesso_nome",
        "perfil_acesso",
        [sa.text("lower(nome)")],
        unique=True,
        schema=APP,
        postgresql_where=sa.text("arquivado_em IS NULL"),
    )
    op.create_index(
        "uq_perfil_acesso_sistema",
        "perfil_acesso",
        ["papel_base"],
        unique=True,
        schema=APP,
        postgresql_where=sa.text("sistema"),
    )
    op.create_table(
        "perfil_permissao",
        sa.Column("perfil_id", sa.Uuid(), nullable=False),
        sa.Column("permissao", sa.Text(), nullable=False),
        sa.Column("ligada", sa.Boolean(), nullable=False),
        sa.Column("alterada_em", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(f"permissao IN ({_PERMISSOES})", name=op.f("ck_perfil_permissao_permissao")),
        sa.ForeignKeyConstraint(["perfil_id"], ["app.perfil_acesso.id"], name=op.f("fk_perfil_permissao_perfil_id")),
        sa.PrimaryKeyConstraint("perfil_id", "permissao", name=op.f("pk_perfil_permissao")),
        schema=APP,
    )
    for perfil_id, nome, papel, permissoes in _PERFIS:
        op.execute(
            f"INSERT INTO app.perfil_acesso (id, nome, papel_base, sistema) "
            f"VALUES ('{perfil_id}', '{nome}', '{papel}', true)"
        )
        for permissao in permissoes:
            op.execute(
                f"INSERT INTO app.perfil_permissao (perfil_id, permissao, ligada) "
                f"VALUES ('{perfil_id}', '{permissao}', true)"
            )

    for tabela in ("perfil_acesso", "perfil_permissao"):
        op.execute(f"ALTER TABLE app.{tabela} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY {tabela}_leitura ON app.{tabela} FOR SELECT USING (true)")
        op.execute(f"GRANT SELECT ON app.{tabela} TO {PAPEL_APP}")
    op.execute(
        f"CREATE POLICY perfil_permissao_admin ON app.perfil_permissao FOR UPDATE USING ({_ADMIN}) WITH CHECK ({_ADMIN})"
    )
    op.execute(f"GRANT UPDATE (ligada, alterada_em) ON app.perfil_permissao TO {PAPEL_APP}")


def downgrade() -> None:
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM app.perfil_permissao WHERE NOT ligada) THEN RAISE EXCEPTION "
        "'há permissões desligadas: ligue-as antes, com aprovação (#281, etapa 4b)'; "
        "END IF; END $$"
    )
    op.drop_table("perfil_permissao", schema=APP)
    op.drop_table("perfil_acesso", schema=APP)
