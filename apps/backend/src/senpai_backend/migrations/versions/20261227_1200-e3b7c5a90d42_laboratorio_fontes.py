"""Laboratório de IA: fontes, licenças e vídeos (F09-02, #278; decisões LC1 a LC7).

- **`lab_fonte`, `lab_licenca` e `lab_video`:** sem dojo. O RLS só deixa o administrador da plataforma ler e gravar.
- **Permissões por coluna:** o `senpai_app` não apaga nada; da licença, só grava a retirada; do vídeo, só a licença, a
  liberação e a retirada. O resto do registro não se altera.
- **`app.video_no_legado`:** diz se um ID do YouTube está entre os vídeos sem licença do legado (#7). O `senpai_app`
  continua sem acesso ao schema `legado`: a função responde só sim ou não.

O downgrade para se houver registros: apagá-los antes exige aprovação.

Revision ID: e3b7c5a90d42
Revises: 4c7a2e9d1b58
Create Date: 2026-12-27 12:00:00+00:00

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e3b7c5a90d42"
down_revision: str | Sequence[str] | None = "4c7a2e9d1b58"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"
PAPEL_APP = "senpai_app"
TABELAS = ("lab_fonte", "lab_licenca", "lab_video")
_ADMIN = "EXISTS (SELECT 1 FROM app.administrador_plataforma AS a WHERE a.usuario_id = (SELECT app.usuario_atual()))"
_ALTERAVEIS = {
    "lab_licenca": "retirada_em, retirada_por",
    "lab_video": "licenca_id, liberado_em, liberado_por, retirado_em, retirado_por",
}
_SQL_NO_LEGADO = """
CREATE FUNCTION app.video_no_legado(id_youtube text) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$ SELECT EXISTS (SELECT 1 FROM legado.video_internet AS v WHERE v.id_legado = id_youtube) $$
"""


def _id() -> sa.Column[object]:
    return sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False)


def _momento(nome: str) -> sa.Column[object]:
    return sa.Column(nome, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "lab_fonte",
        _id(),
        sa.Column("tipo", sa.Text(), nullable=False),
        sa.Column("nome", sa.Text(), nullable=False),
        sa.Column("endereco", sa.Text(), nullable=True),
        sa.Column("criada_por", sa.Uuid(), nullable=False),
        _momento("criada_em"),
        sa.CheckConstraint("tipo IN ('youtube', 'propria')", name=op.f("ck_lab_fonte_tipo")),
        sa.CheckConstraint("length(nome) BETWEEN 1 AND 200", name=op.f("ck_lab_fonte_nome")),
        sa.CheckConstraint("length(endereco) BETWEEN 1 AND 300", name=op.f("ck_lab_fonte_endereco")),
        sa.ForeignKeyConstraint(["criada_por"], ["app.usuario.id"], name=op.f("fk_lab_fonte_criada_por")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_fonte")),
        schema=APP,
    )
    op.create_table(
        "lab_licenca",
        _id(),
        sa.Column("fonte_id", sa.Uuid(), nullable=False),
        sa.Column("permite_treino", sa.Boolean(), nullable=False),
        sa.Column("permite_comercial", sa.Boolean(), nullable=False),
        sa.Column("vale_de", sa.Date(), nullable=False),
        sa.Column("vale_ate", sa.Date(), nullable=True),
        sa.Column("sem_menores", sa.Boolean(), nullable=False),
        sa.Column("filmados_autorizaram", sa.Boolean(), nullable=False),
        sa.Column("referencia", sa.Text(), nullable=False),
        sa.Column("criada_por", sa.Uuid(), nullable=False),
        _momento("criada_em"),
        sa.Column("retirada_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retirada_por", sa.Uuid(), nullable=True),
        sa.CheckConstraint("vale_ate IS NULL OR vale_ate >= vale_de", name=op.f("ck_lab_licenca_validade")),
        sa.CheckConstraint("length(referencia) BETWEEN 1 AND 200", name=op.f("ck_lab_licenca_referencia")),
        sa.CheckConstraint("(retirada_em IS NULL) = (retirada_por IS NULL)", name=op.f("ck_lab_licenca_retirada")),
        sa.ForeignKeyConstraint(["fonte_id"], ["app.lab_fonte.id"], name=op.f("fk_lab_licenca_fonte_id")),
        sa.ForeignKeyConstraint(["criada_por"], ["app.usuario.id"], name=op.f("fk_lab_licenca_criada_por")),
        sa.ForeignKeyConstraint(["retirada_por"], ["app.usuario.id"], name=op.f("fk_lab_licenca_retirada_por")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_licenca")),
        sa.UniqueConstraint("id", "fonte_id", name=op.f("uq_lab_licenca_id_fonte_id")),
        schema=APP,
    )
    op.create_index(op.f("ix_lab_licenca_fonte_id"), "lab_licenca", ["fonte_id"], unique=False, schema=APP)
    op.create_table(
        "lab_video",
        _id(),
        sa.Column("fonte_id", sa.Uuid(), nullable=False),
        sa.Column("licenca_id", sa.Uuid(), nullable=True),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("tamanho_bytes", sa.BigInteger(), nullable=False),
        sa.Column("youtube_id", sa.Text(), nullable=True),
        sa.Column("finalidade", sa.Text(), nullable=False),
        sa.Column("criado_por", sa.Uuid(), nullable=False),
        _momento("criado_em"),
        sa.Column("liberado_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("liberado_por", sa.Uuid(), nullable=True),
        sa.Column("retirado_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retirado_por", sa.Uuid(), nullable=True),
        sa.CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name=op.f("ck_lab_video_sha256_hex")),
        sa.CheckConstraint("tamanho_bytes > 0", name=op.f("ck_lab_video_tamanho")),
        sa.CheckConstraint("youtube_id ~ '^[A-Za-z0-9_-]{11}$'", name=op.f("ck_lab_video_youtube_id")),
        sa.CheckConstraint("finalidade IN ('treino', 'referencia')", name=op.f("ck_lab_video_finalidade")),
        sa.CheckConstraint("(retirado_em IS NULL) = (retirado_por IS NULL)", name=op.f("ck_lab_video_retirada")),
        sa.CheckConstraint("(liberado_em IS NULL) = (liberado_por IS NULL)", name=op.f("ck_lab_video_liberacao")),
        sa.ForeignKeyConstraint(["fonte_id"], ["app.lab_fonte.id"], name=op.f("fk_lab_video_fonte_id")),
        sa.ForeignKeyConstraint(
            ["licenca_id", "fonte_id"],
            ["app.lab_licenca.id", "app.lab_licenca.fonte_id"],
            name=op.f("fk_lab_video_licenca_id"),
        ),
        sa.ForeignKeyConstraint(["criado_por"], ["app.usuario.id"], name=op.f("fk_lab_video_criado_por")),
        sa.ForeignKeyConstraint(["liberado_por"], ["app.usuario.id"], name=op.f("fk_lab_video_liberado_por")),
        sa.ForeignKeyConstraint(["retirado_por"], ["app.usuario.id"], name=op.f("fk_lab_video_retirado_por")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_video")),
        sa.UniqueConstraint("sha256", name=op.f("uq_lab_video_sha256")),
        sa.UniqueConstraint("youtube_id", name=op.f("uq_lab_video_youtube_id")),
        schema=APP,
    )
    for coluna in ("fonte_id", "licenca_id"):
        op.create_index(op.f(f"ix_lab_video_{coluna}"), "lab_video", [coluna], unique=False, schema=APP)

    for tabela in TABELAS:
        op.execute(f"ALTER TABLE app.{tabela} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY {tabela}_admin ON app.{tabela} USING ({_ADMIN}) WITH CHECK ({_ADMIN})")
        op.execute(f"GRANT SELECT, INSERT ON app.{tabela} TO {PAPEL_APP}")
    for tabela, colunas in _ALTERAVEIS.items():
        op.execute(f"GRANT UPDATE ({colunas}) ON app.{tabela} TO {PAPEL_APP}")

    op.execute(_SQL_NO_LEGADO)
    op.execute("REVOKE ALL ON FUNCTION app.video_no_legado(text) FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION app.video_no_legado(text) TO {PAPEL_APP}")


def downgrade() -> None:
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM app.lab_fonte) THEN RAISE EXCEPTION "
        "'há fontes no laboratório: apague-as antes, com aprovação (F09-02, #278)'; "
        "END IF; END $$"
    )
    op.execute("DROP FUNCTION app.video_no_legado(text)")
    for tabela in reversed(TABELAS):
        op.drop_table(tabela, schema=APP)
