"""Validade do MFA por navegador (#316; ADR 0010, adendo MFA-3).

- **`navegador_confirmado`:** da conta, sem RLS, como as outras da identidade. Guarda o SHA-256 do token do navegador
  e quando o código foi conferido. O `senpai_app` lê, grava e encerra; não apaga.
- **`ajuste_identidade`:** uma linha só, com o prazo em horas (24 no começo; 0 pede o código sempre; até 168). O login
  lê o prazo antes de haver sessão, então todos leem; só o administrador da plataforma muda (RLS).
- **`sessao_usuario.fator`:** ganha `navegador`, a sessão aberta sem pedir o código de novo.
- **`app.excluir_titular`:** apaga também os navegadores do titular, e os do menor que fica sem responsável deixam de
  valer. O corpo é o da revisão `c4e8b2d95f17`, com essas linhas a mais.

O downgrade apaga as confirmações e o prazo: o código volta a ser pedido em todo login. As sessões ficam.

Revision ID: e7c1a94b2d60
Revises: d8b3f6a05c27
Create Date: 2026-12-31 18:00:00+00:00

"""

from __future__ import annotations

import importlib.util
from collections.abc import Sequence
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision: str = "e7c1a94b2d60"
down_revision: str | Sequence[str] | None = "d8b3f6a05c27"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"
PAPEL_APP = "senpai_app"
_ADMIN = "EXISTS (SELECT 1 FROM app.administrador_plataforma AS a WHERE a.usuario_id = (SELECT app.usuario_atual()))"

_MARCA_SESSOES = "    DELETE FROM app.sessao_usuario WHERE usuario_id = titular;\n"
_NAVEGADORES = "    DELETE FROM app.navegador_confirmado WHERE usuario_id = titular;\n"
_MARCA_MENOR = (
    "        UPDATE app.sessao_usuario SET revogada_em = agora WHERE usuario_id = menor AND revogada_em IS NULL;\n"
)
_NAVEGADORES_MENOR = (
    "        UPDATE app.navegador_confirmado SET encerrado_em = agora "
    "WHERE usuario_id = menor AND encerrado_em IS NULL;\n"
)


def _excluir(novo: bool) -> str:
    """O corpo de `app.excluir_titular` (as migrações não mudam depois de aplicadas)."""
    caminho = Path(__file__).with_name("20261227_2300-c4e8b2d95f17_celular_confiavel.py")
    spec = importlib.util.spec_from_file_location("senpai_migracao_c4e8b2d95f17", caminho)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    sql: str = modulo._excluir(novo=True)
    if not novo:
        return sql
    assert sql.count(_MARCA_SESSOES) == 1 and sql.count(_MARCA_MENOR) == 1
    sql = sql.replace(_MARCA_SESSOES, _MARCA_SESSOES + _NAVEGADORES, 1)
    return sql.replace(_MARCA_MENOR, _NAVEGADORES_MENOR + _MARCA_MENOR, 1)


def _fatores(*fatores: str) -> None:
    nome = op.f("ck_sessao_usuario_fator")
    op.drop_constraint(nome, "sessao_usuario", schema=APP, type_="check")
    lista = ", ".join(f"'{fator}'" for fator in fatores)
    op.create_check_constraint(nome, "sessao_usuario", f"fator IN ({lista})", schema=APP)


def upgrade() -> None:
    op.create_table(
        "navegador_confirmado",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("token_sha256", sa.Text(), nullable=False),
        sa.Column("confirmado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("encerrado_em", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("token_sha256 ~ '^[0-9a-f]{64}$'", name=op.f("ck_navegador_confirmado_token_sha256_hex")),
        sa.ForeignKeyConstraint(["usuario_id"], ["app.usuario.id"], name=op.f("fk_navegador_confirmado_usuario_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_navegador_confirmado")),
        sa.UniqueConstraint("token_sha256", name=op.f("uq_navegador_confirmado_token_sha256")),
        schema=APP,
    )
    op.create_index(
        op.f("ix_navegador_confirmado_usuario_id"), "navegador_confirmado", ["usuario_id"], unique=False, schema=APP
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE (encerrado_em) ON app.navegador_confirmado TO {PAPEL_APP}")

    op.create_table(
        "ajuste_identidade",
        sa.Column("id", sa.Integer(), autoincrement=False, server_default=sa.text("1"), nullable=False),
        sa.Column("validade_mfa_h", sa.Integer(), server_default=sa.text("24"), nullable=False),
        sa.Column("alterado_em", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("id = 1", name=op.f("ck_ajuste_identidade_linha_unica")),
        sa.CheckConstraint("validade_mfa_h BETWEEN 0 AND 168", name=op.f("ck_ajuste_identidade_validade_mfa_h")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ajuste_identidade")),
        schema=APP,
    )
    op.execute("INSERT INTO app.ajuste_identidade DEFAULT VALUES")
    op.execute("ALTER TABLE app.ajuste_identidade ENABLE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY ajuste_identidade_leitura ON app.ajuste_identidade FOR SELECT USING (true)")
    op.execute(
        f"CREATE POLICY ajuste_identidade_admin ON app.ajuste_identidade FOR UPDATE USING ({_ADMIN}) WITH CHECK ({_ADMIN})"
    )
    op.execute(f"GRANT SELECT, UPDATE (validade_mfa_h, alterado_em) ON app.ajuste_identidade TO {PAPEL_APP}")

    _fatores("codigo", "recuperacao", "celular", "navegador")
    op.execute(_excluir(novo=True))


def downgrade() -> None:
    op.execute(_excluir(novo=False))
    op.execute("UPDATE app.sessao_usuario SET fator = NULL WHERE fator = 'navegador'")
    _fatores("codigo", "recuperacao", "celular")
    op.drop_table("ajuste_identidade", schema=APP)
    op.drop_table("navegador_confirmado", schema=APP)
