"""Celular confiável (#287; proposta A6 da trilha SenpAI Mobile; ADR 0011, adendo).

- **`celular_confiavel`:** da conta, sem RLS, como as outras da identidade. Guarda a chave pública (EC P-256) do
  celular, o nome dele e a validade. O `senpai_app` lê, grava e altera; não apaga.
- **`sessao_usuario`:** ganha `fator` (como o segundo fator foi conferido; nulo nas sessões antigas e sem MFA),
  `celular_id` (o celular da sessão ou do desafio) e o desafio da pré-sessão, com a validade dele. O desafio fica
  inteiro porque o servidor remonta o texto assinado; sem a chave do celular ele não serve para nada.
- **`app.excluir_titular`:** apaga também os celulares do titular, e os do menor que fica sem responsável (suspenso)
  deixam de valer. O corpo é o da revisão `4c7a2e9d1b58`, com essas linhas a mais.

O downgrade apaga os registros de celulares: as pessoas voltam a usar o código do autenticador.

Revision ID: c4e8b2d95f17
Revises: a6d1f8c37e25
Create Date: 2026-12-27 23:00:00+00:00

"""

from __future__ import annotations

import importlib.util
from collections.abc import Sequence
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision: str = "c4e8b2d95f17"
down_revision: str | Sequence[str] | None = "a6d1f8c37e25"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"
PAPEL_APP = "senpai_app"

_MARCA_SESSOES = "    DELETE FROM app.sessao_usuario WHERE usuario_id = titular;\n"
_CELULARES = "    DELETE FROM app.celular_confiavel WHERE usuario_id = titular;\n"
_MARCA_MENOR = (
    "        UPDATE app.sessao_usuario SET revogada_em = agora WHERE usuario_id = menor AND revogada_em IS NULL;\n"
)
_CELULARES_MENOR = (
    "        UPDATE app.celular_confiavel SET removido_em = agora WHERE usuario_id = menor AND removido_em IS NULL;\n"
)


def _excluir(novo: bool) -> str:
    """O corpo de `app.excluir_titular` (as migrações não mudam depois de aplicadas)."""
    caminho = Path(__file__).with_name("20261224_1800-4c7a2e9d1b58_transmissao.py")
    spec = importlib.util.spec_from_file_location("senpai_migracao_4c7a2e9d1b58", caminho)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    sql: str = modulo._excluir(novo=True)
    if not novo:
        return sql
    assert sql.count(_MARCA_SESSOES) == 1 and sql.count(_MARCA_MENOR) == 1
    sql = sql.replace(_MARCA_SESSOES, _MARCA_SESSOES + _CELULARES, 1)
    return sql.replace(_MARCA_MENOR, _CELULARES_MENOR + _MARCA_MENOR, 1)


def upgrade() -> None:
    op.create_table(
        "celular_confiavel",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("nome", sa.Text(), nullable=False),
        sa.Column("chave_publica", sa.LargeBinary(), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("ultimo_uso_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expira_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("removido_em", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("length(nome) BETWEEN 1 AND 60", name=op.f("ck_celular_confiavel_nome")),
        sa.CheckConstraint("octet_length(chave_publica) = 91", name=op.f("ck_celular_confiavel_chave_publica")),
        sa.ForeignKeyConstraint(["usuario_id"], ["app.usuario.id"], name=op.f("fk_celular_confiavel_usuario_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_celular_confiavel")),
        schema=APP,
    )
    op.create_index(
        op.f("ix_celular_confiavel_usuario_id"), "celular_confiavel", ["usuario_id"], unique=False, schema=APP
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON app.celular_confiavel TO {PAPEL_APP}")

    op.add_column("sessao_usuario", sa.Column("fator", sa.Text(), nullable=True), schema=APP)
    op.add_column("sessao_usuario", sa.Column("celular_id", sa.Uuid(), nullable=True), schema=APP)
    op.add_column("sessao_usuario", sa.Column("desafio", sa.Text(), nullable=True), schema=APP)
    op.add_column(
        "sessao_usuario", sa.Column("desafio_expira_em", sa.DateTime(timezone=True), nullable=True), schema=APP
    )
    op.create_check_constraint(
        op.f("ck_sessao_usuario_fator"),
        "sessao_usuario",
        "fator IN ('codigo', 'recuperacao', 'celular')",
        schema=APP,
    )
    op.create_foreign_key(
        op.f("fk_sessao_usuario_celular_id"),
        "sessao_usuario",
        "celular_confiavel",
        ["celular_id"],
        ["id"],
        source_schema=APP,
        referent_schema=APP,
    )
    op.create_index(op.f("ix_sessao_usuario_celular_id"), "sessao_usuario", ["celular_id"], unique=False, schema=APP)
    op.execute(_excluir(novo=True))


def downgrade() -> None:
    op.execute(_excluir(novo=False))
    op.drop_index(op.f("ix_sessao_usuario_celular_id"), table_name="sessao_usuario", schema=APP)
    op.drop_constraint(op.f("fk_sessao_usuario_celular_id"), "sessao_usuario", schema=APP, type_="foreignkey")
    op.drop_constraint(op.f("ck_sessao_usuario_fator"), "sessao_usuario", schema=APP, type_="check")
    for coluna in ("desafio_expira_em", "desafio", "celular_id", "fator"):
        op.drop_column("sessao_usuario", coluna, schema=APP)
    op.drop_table("celular_confiavel", schema=APP)
