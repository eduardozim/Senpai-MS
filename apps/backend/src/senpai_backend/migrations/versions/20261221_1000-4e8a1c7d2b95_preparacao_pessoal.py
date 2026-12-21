"""Preparação física do usuário: consentimento pessoal e backup na nuvem (SenpAI Mobile A2, Senpai_Mobile_Android#2; ADR 0012).

- **Consentimento pessoal:** `consentimento.dojo_id` passa a aceitar nulo, só para as finalidades pessoais
  (`preparacao-ia`); `servico` e `treino` continuam exigindo o dojo (regra `ck_consentimento_dojo`). Um vigente por
  titular e finalidade pessoal (`uq_consentimento_pessoal_vigente`: no índice por dojo, dois nulos não colidem). A
  política `consentimento_pessoal` se soma à do dojo: só o próprio titular vê e grava os pessoais.
- **`preparacao_backup`:** o documento `senpai.treino` do app, um por usuário, com versão para o `If-Match`. Só o dono
  lê e grava (RLS); o `senpai_app` não apaga: só a exclusão do titular (SECURITY DEFINER) apaga.
- **`app.excluir_titular`:** apaga também o backup. O corpo é o da revisão `9d4b2f7a6c18`, com essa linha a mais.

O downgrade para se houver backups ou consentimentos pessoais: apagá-los antes exige aprovação.

Revision ID: 4e8a1c7d2b95
Revises: 9d4b2f7a6c18
Create Date: 2026-12-21 10:00:00+00:00

"""

from __future__ import annotations

import importlib.util
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "4e8a1c7d2b95"
down_revision: str | Sequence[str] | None = "9d4b2f7a6c18"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"
PAPEL_APP = "senpai_app"
_FINALIDADES_ANTES = "finalidade IN ('servico', 'treino')"
_FINALIDADES = "finalidade IN ('servico', 'treino', 'preparacao-ia')"
_DOJO = "(finalidade IN ('servico', 'treino')) = (dojo_id IS NOT NULL)"
_PESSOAL = "dojo_id IS NULL AND titular_id = (SELECT app.usuario_atual())"
_DONO = "usuario_id = (SELECT app.usuario_atual())"
_SHA256 = "sha256 ~ '^[0-9a-f]{64}$'"


def _administracao() -> ModuleType:
    """A revisão anterior, de onde vem o corpo atual de `app.excluir_titular`."""
    caminho = Path(__file__).with_name("20261216_1800-9d4b2f7a6c18_administracao.py")
    spec = importlib.util.spec_from_file_location("senpai_migracao_9d4b2f7a6c18", caminho)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


_MARCA = "    DELETE FROM app.consentimento WHERE titular_id = titular;\n"
_BACKUP = "    DELETE FROM app.preparacao_backup WHERE usuario_id = titular;\n"


def _excluir(novo: bool) -> str:
    anterior = _administracao()
    sql: str = anterior._excluir(anterior._anterior()._SQL_EXCLUIR, novo=True)
    if not novo:
        return sql
    assert sql.count(_MARCA) == 1
    return sql.replace(_MARCA, _MARCA + _BACKUP, 1)


def upgrade() -> None:
    op.alter_column("consentimento", "dojo_id", existing_type=sa.Uuid(), nullable=True, schema=APP)
    op.drop_constraint(op.f("ck_consentimento_finalidade"), "consentimento", schema=APP, type_="check")
    op.create_check_constraint(op.f("ck_consentimento_finalidade"), "consentimento", _FINALIDADES, schema=APP)
    op.create_check_constraint(op.f("ck_consentimento_dojo"), "consentimento", _DOJO, schema=APP)
    op.create_index(
        "uq_consentimento_pessoal_vigente",
        "consentimento",
        ["titular_id", "finalidade"],
        unique=True,
        schema=APP,
        postgresql_where=sa.text("dojo_id IS NULL AND revogado_em IS NULL"),
    )
    op.execute(f"CREATE POLICY consentimento_pessoal ON app.consentimento USING ({_PESSOAL}) WITH CHECK ({_PESSOAL})")

    op.create_table(
        "preparacao_backup",
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("versao", sa.Integer(), nullable=False),
        sa.Column("documento", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("tamanho_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("atualizado_em", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("versao >= 1", name=op.f("ck_preparacao_backup_versao")),
        sa.CheckConstraint("tamanho_bytes > 0", name=op.f("ck_preparacao_backup_tamanho")),
        sa.CheckConstraint(_SHA256, name=op.f("ck_preparacao_backup_sha256_hex")),
        sa.ForeignKeyConstraint(["usuario_id"], ["app.usuario.id"], name=op.f("fk_preparacao_backup_usuario_id")),
        sa.PrimaryKeyConstraint("usuario_id", name=op.f("pk_preparacao_backup")),
        schema=APP,
    )
    op.execute("ALTER TABLE app.preparacao_backup ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY preparacao_backup_dono ON app.preparacao_backup USING ({_DONO}) WITH CHECK ({_DONO})")
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON app.preparacao_backup TO {PAPEL_APP}")

    op.execute(_excluir(novo=True))


def downgrade() -> None:
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM app.preparacao_backup) "
        "OR EXISTS (SELECT 1 FROM app.consentimento WHERE dojo_id IS NULL) THEN RAISE EXCEPTION "
        "'há backups ou consentimentos pessoais da preparação física: apague-os antes, com aprovação (A2, Senpai_Mobile_Android#2)'; "
        "END IF; END $$"
    )
    op.execute(_excluir(novo=False))
    op.drop_table("preparacao_backup", schema=APP)
    op.execute("DROP POLICY consentimento_pessoal ON app.consentimento")
    op.drop_index("uq_consentimento_pessoal_vigente", table_name="consentimento", schema=APP)
    op.drop_constraint(op.f("ck_consentimento_dojo"), "consentimento", schema=APP, type_="check")
    op.drop_constraint(op.f("ck_consentimento_finalidade"), "consentimento", schema=APP, type_="check")
    op.create_check_constraint(op.f("ck_consentimento_finalidade"), "consentimento", _FINALIDADES_ANTES, schema=APP)
    op.alter_column("consentimento", "dojo_id", existing_type=sa.Uuid(), nullable=False, schema=APP)
