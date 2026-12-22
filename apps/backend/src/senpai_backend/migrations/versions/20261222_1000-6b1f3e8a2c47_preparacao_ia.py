"""IA da preparação física: tarefas e fotos de ficha (SenpAI Mobile A3 + A4, Senpai_Mobile_Android#3; ADR 0013).

- **Fila:** `tarefa` ganha os tipos `ia-ficha` e `ia-leitura`, da conta como a exportação (`dojo_id` nulo, `titular_id`
  preenchido; as regras `ck_tarefa_dojo` e `ck_tarefa_titular` não mudam). A coluna `resultado` guarda a resposta
  validada da IA, só nas tarefas de IA concluídas (`ck_tarefa_resultado_ia`); a limpeza a apaga 24 h depois.
- **`preparacao_foto`:** a foto da ficha, enviada em três passos como os vídeos. O arquivo existe só até o fim da
  leitura (ou 24 h). Só o dono lê e grava (RLS); o `senpai_app` não apaga: só a exclusão do titular apaga a linha.
- **`app.excluir_titular`:** apaga também as fotos. O corpo é o da revisão `4e8a1c7d2b95`, com essa linha a mais. As
  tarefas de IA já saem pela regra das tarefas do titular.

O downgrade para se houver tarefas de IA ou fotos: apagá-las antes exige aprovação.

Revision ID: 6b1f3e8a2c47
Revises: 4e8a1c7d2b95
Create Date: 2026-12-22 10:00:00+00:00

"""

from __future__ import annotations

import importlib.util
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "6b1f3e8a2c47"
down_revision: str | Sequence[str] | None = "4e8a1c7d2b95"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"
PAPEL_APP = "senpai_app"
_TIPOS_ANTES = "tipo IN ('analise', 'exportacao', 'exclusao')"
_TIPOS = "tipo IN ('analise', 'exportacao', 'exclusao', 'ia-ficha', 'ia-leitura')"
_RESULTADO = "resultado IS NULL OR (tipo IN ('ia-ficha', 'ia-leitura') AND situacao = 'concluida')"
_DONO = "usuario_id = (SELECT app.usuario_atual())"
_SHA256 = "sha256 ~ '^[0-9a-f]{64}$'"


def _preparacao() -> ModuleType:
    """A revisão anterior, de onde vem o corpo atual de `app.excluir_titular`."""
    caminho = Path(__file__).with_name("20261221_1000-4e8a1c7d2b95_preparacao_pessoal.py")
    spec = importlib.util.spec_from_file_location("senpai_migracao_4e8a1c7d2b95", caminho)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


_MARCA = "    DELETE FROM app.preparacao_backup WHERE usuario_id = titular;\n"
_FOTOS = "    DELETE FROM app.preparacao_foto WHERE usuario_id = titular;\n"


def _excluir(novo: bool) -> str:
    sql: str = _preparacao()._excluir(novo=True)
    if not novo:
        return sql
    assert sql.count(_MARCA) == 1
    return sql.replace(_MARCA, _MARCA + _FOTOS, 1)


def upgrade() -> None:
    op.drop_constraint(op.f("ck_tarefa_tipo"), "tarefa", schema=APP, type_="check")
    op.create_check_constraint(op.f("ck_tarefa_tipo"), "tarefa", _TIPOS, schema=APP)
    op.add_column("tarefa", sa.Column("resultado", postgresql.JSONB(astext_type=sa.Text()), nullable=True), schema=APP)
    op.create_check_constraint(op.f("ck_tarefa_resultado_ia"), "tarefa", _RESULTADO, schema=APP)

    op.create_table(
        "preparacao_foto",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("tamanho_bytes", sa.Integer(), nullable=False),
        sa.Column("tipo_midia", sa.Text(), nullable=False),
        sa.Column("situacao", sa.Text(), server_default=sa.text("'pendente'"), nullable=False),
        sa.Column("storage_ref", sa.Text(), nullable=True),
        sa.Column("criada_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("enviada_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("apagada_em", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "situacao IN ('pendente', 'enviada', 'apagada', 'expirada')", name=op.f("ck_preparacao_foto_situacao")
        ),
        sa.CheckConstraint(
            "tipo_midia IN ('image/jpeg', 'image/png', 'image/webp')", name=op.f("ck_preparacao_foto_tipo_midia")
        ),
        sa.CheckConstraint(_SHA256, name=op.f("ck_preparacao_foto_sha256_hex")),
        sa.CheckConstraint("tamanho_bytes > 0", name=op.f("ck_preparacao_foto_tamanho")),
        sa.CheckConstraint(
            "(situacao = 'enviada') = (storage_ref IS NOT NULL)", name=op.f("ck_preparacao_foto_arquivo")
        ),
        sa.CheckConstraint(
            "(situacao = 'pendente') = (enviada_em IS NULL AND apagada_em IS NULL)",
            name=op.f("ck_preparacao_foto_envio"),
        ),
        sa.ForeignKeyConstraint(["usuario_id"], ["app.usuario.id"], name=op.f("fk_preparacao_foto_usuario_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_preparacao_foto")),
        schema=APP,
    )
    op.create_index(op.f("ix_preparacao_foto_usuario_id"), "preparacao_foto", ["usuario_id"], unique=False, schema=APP)
    op.execute("ALTER TABLE app.preparacao_foto ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY preparacao_foto_dono ON app.preparacao_foto USING ({_DONO}) WITH CHECK ({_DONO})")
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON app.preparacao_foto TO {PAPEL_APP}")

    op.execute(_excluir(novo=True))


def downgrade() -> None:
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM app.preparacao_foto) "
        "OR EXISTS (SELECT 1 FROM app.tarefa WHERE tipo IN ('ia-ficha', 'ia-leitura')) THEN RAISE EXCEPTION "
        "'há tarefas de IA ou fotos da preparação física: apague-as antes, com aprovação (A3 + A4, Senpai_Mobile_Android#3)'; "
        "END IF; END $$"
    )
    op.execute(_excluir(novo=False))
    op.drop_index(op.f("ix_preparacao_foto_usuario_id"), table_name="preparacao_foto", schema=APP)
    op.drop_table("preparacao_foto", schema=APP)
    op.drop_constraint(op.f("ck_tarefa_resultado_ia"), "tarefa", schema=APP, type_="check")
    op.drop_column("tarefa", "resultado", schema=APP)
    op.drop_constraint(op.f("ck_tarefa_tipo"), "tarefa", schema=APP, type_="check")
    op.create_check_constraint(op.f("ck_tarefa_tipo"), "tarefa", _TIPOS_ANTES, schema=APP)
