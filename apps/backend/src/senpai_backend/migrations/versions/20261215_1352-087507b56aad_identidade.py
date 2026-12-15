"""Identidade: perfil completo, credenciais, MFA, sessões, tokens e limites (F06-03, #108; decisão P2).

- `app.usuario` ganha data de nascimento, situação, confirmação de e-mail e `atualizado_em`, e passa a exigir o
  e-mail em minúsculas. As colunas obrigatórias entram sem valor padrão: a revisão foi feita com a tabela vazia.
- Tabelas novas: `credencial`, `codigo_recuperacao`, `sessao_usuario`, `token_uso_unico` e `limite_tentativa`.

O downgrade apaga as tabelas novas e as colunas acrescentadas, com as contas e sessões: só com aprovação.

Revision ID: 087507b56aad
Revises: a467db8067c2
Create Date: 2026-12-15 13:52:45.773825+00:00

"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision: str = "087507b56aad"
down_revision: str | Sequence[str] | None = "a467db8067c2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"


def _criado_em(nome: str = "criado_em") -> sa.Column[datetime]:
    return sa.Column(nome, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)


def _usuario_fk(tabela: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(["usuario_id"], ["app.usuario.id"], name=op.f(f"fk_{tabela}_usuario_id"))


def upgrade() -> None:
    op.add_column("usuario", sa.Column("data_nascimento", sa.Date(), nullable=False), schema=APP)
    op.add_column(
        "usuario",
        sa.Column("situacao", sa.Text(), server_default=sa.text("'pendente_email'"), nullable=False),
        schema=APP,
    )
    op.add_column("usuario", sa.Column("email_confirmado_em", sa.DateTime(timezone=True), nullable=True), schema=APP)
    op.add_column("usuario", _criado_em("atualizado_em"), schema=APP)
    op.create_check_constraint(op.f("ck_usuario_email_minusculo"), "usuario", "email = lower(email)", schema=APP)
    op.create_check_constraint(
        op.f("ck_usuario_situacao"), "usuario", "situacao IN ('pendente_email', 'ativa', 'suspensa')", schema=APP
    )

    op.create_table(
        "credencial",
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("senha_hash", sa.Text(), nullable=False),
        _criado_em("senha_alterada_em"),
        sa.Column("mfa_segredo_cifrado", sa.LargeBinary(), nullable=True),
        sa.Column("mfa_ativado_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("mfa_ultimo_passo", sa.BigInteger(), nullable=True),
        _usuario_fk("credencial"),
        sa.PrimaryKeyConstraint("usuario_id", name=op.f("pk_credencial")),
        schema=APP,
    )
    op.create_table(
        "codigo_recuperacao",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("codigo_hmac", sa.Text(), nullable=False),
        _criado_em(),
        sa.Column("usado_em", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("codigo_hmac ~ '^[0-9a-f]{64}$'", name=op.f("ck_codigo_recuperacao_codigo_hmac_hex")),
        _usuario_fk("codigo_recuperacao"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_codigo_recuperacao")),
        schema=APP,
    )
    op.create_index(
        op.f("ix_codigo_recuperacao_usuario_id"), "codigo_recuperacao", ["usuario_id"], unique=False, schema=APP
    )
    op.create_table(
        "sessao_usuario",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("token_sha256", sa.Text(), nullable=False),
        sa.Column("estado", sa.Text(), nullable=False),
        sa.Column("tentativas_mfa", sa.Integer(), server_default=sa.text("0"), nullable=False),
        _criado_em("criada_em"),
        sa.Column("ultimo_uso_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expira_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revogada_em", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("estado IN ('pendente_mfa', 'ativa')", name=op.f("ck_sessao_usuario_estado")),
        sa.CheckConstraint("token_sha256 ~ '^[0-9a-f]{64}$'", name=op.f("ck_sessao_usuario_token_sha256_hex")),
        _usuario_fk("sessao_usuario"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sessao_usuario")),
        sa.UniqueConstraint("token_sha256", name=op.f("uq_sessao_usuario_token_sha256")),
        schema=APP,
    )
    op.create_index(op.f("ix_sessao_usuario_usuario_id"), "sessao_usuario", ["usuario_id"], unique=False, schema=APP)
    op.create_table(
        "token_uso_unico",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("finalidade", sa.Text(), nullable=False),
        sa.Column("token_sha256", sa.Text(), nullable=False),
        _criado_em(),
        sa.Column("expira_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("usado_em", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "finalidade IN ('confirmacao_email', 'recuperacao')", name=op.f("ck_token_uso_unico_finalidade")
        ),
        sa.CheckConstraint("token_sha256 ~ '^[0-9a-f]{64}$'", name=op.f("ck_token_uso_unico_token_sha256_hex")),
        _usuario_fk("token_uso_unico"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_token_uso_unico")),
        sa.UniqueConstraint("token_sha256", name=op.f("uq_token_uso_unico_token_sha256")),
        schema=APP,
    )
    op.create_index(op.f("ix_token_uso_unico_usuario_id"), "token_uso_unico", ["usuario_id"], unique=False, schema=APP)
    op.create_table(
        "limite_tentativa",
        sa.Column("chave", sa.Text(), nullable=False),
        sa.Column("janela_inicio", sa.DateTime(timezone=True), nullable=False),
        sa.Column("contagem", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("chave", name=op.f("pk_limite_tentativa")),
        schema=APP,
    )


def downgrade() -> None:
    op.drop_table("limite_tentativa", schema=APP)
    op.drop_index(op.f("ix_token_uso_unico_usuario_id"), table_name="token_uso_unico", schema=APP)
    op.drop_table("token_uso_unico", schema=APP)
    op.drop_index(op.f("ix_sessao_usuario_usuario_id"), table_name="sessao_usuario", schema=APP)
    op.drop_table("sessao_usuario", schema=APP)
    op.drop_index(op.f("ix_codigo_recuperacao_usuario_id"), table_name="codigo_recuperacao", schema=APP)
    op.drop_table("codigo_recuperacao", schema=APP)
    op.drop_table("credencial", schema=APP)
    op.drop_constraint(op.f("ck_usuario_situacao"), "usuario", schema=APP, type_="check")
    op.drop_constraint(op.f("ck_usuario_email_minusculo"), "usuario", schema=APP, type_="check")
    op.drop_column("usuario", "atualizado_em", schema=APP)
    op.drop_column("usuario", "email_confirmado_em", schema=APP)
    op.drop_column("usuario", "situacao", schema=APP)
    op.drop_column("usuario", "data_nascimento", schema=APP)
