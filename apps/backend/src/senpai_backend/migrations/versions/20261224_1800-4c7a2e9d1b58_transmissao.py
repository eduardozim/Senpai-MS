"""Transmissão ao vivo dos keypoints de cada câmera (F08-06a, #223; decisões L3 a L8).

- **`transmissao`:** uma câmera da sessão, aberta pela API e alimentada pelo WebSocket. Guarda a posição (quadros,
  pedaços gravados, último quadro e o estado da validação, sem keypoints), o início no relógio do servidor e as
  métricas. RLS por dojo, como o resto do conteúdo; o `senpai_app` não apaga.
- **`app.arquivos_do_titular`:** passa a listar também os pedaços das transmissões abertas do titular. O corpo é o da
  revisão `7c2e4a9b1d60`, com essa parte a mais.
- **`app.excluir_titular`:** apaga também as transmissões, antes dos keypoints e dos vídeos a que elas apontam. O
  corpo é o da revisão `6b1f3e8a2c47`, com essa linha a mais.

O downgrade para se houver transmissões: apagá-las antes exige aprovação.

Revision ID: 4c7a2e9d1b58
Revises: 9b4d2f6e8a31
Create Date: 2026-12-24 18:00:00+00:00

"""

from __future__ import annotations

import importlib.util
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "4c7a2e9d1b58"
down_revision: str | Sequence[str] | None = "9b4d2f6e8a31"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"
PAPEL_APP = "senpai_app"
_DOJO_ATUAL = "(SELECT app.dojo_atual())"
_SESSOES = "SELECT s.id FROM app.sessao_analise AS s WHERE s.criada_por = titular"


def _revisao(arquivo: str, nome: str) -> ModuleType:
    caminho = Path(__file__).with_name(arquivo)
    spec = importlib.util.spec_from_file_location(nome, caminho)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


# --- app.arquivos_do_titular ---------------------------------------------------------------------------------------

_MARCA_ARQUIVOS = "    UNION ALL\n    SELECT x.storage_ref FROM app.exportacao AS x\n"
_PEDACOS = f"""    UNION ALL
    SELECT 'dojos/' || t.dojo_id::text || '/transmissoes/' || t.id::text || '/' || lpad(n::text, 8, '0')
    FROM app.transmissao AS t, generate_series(0, t.lotes) AS n
    WHERE t.sessao_id IN ({_SESSOES}) AND t.situacao = 'aberta'
"""


def _arquivos(novo: bool) -> str:
    sql: str = _revisao(
        "20261216_1400-7c2e4a9b1d60_exportacao_e_exclusao.py", "senpai_migracao_7c2e4a9b1d60"
    )._SQL_ARQUIVOS
    sql = sql.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)
    if not novo:
        return sql
    assert sql.count(_MARCA_ARQUIVOS) == 1
    return sql.replace(_MARCA_ARQUIVOS, _PEDACOS + _MARCA_ARQUIVOS, 1)


# --- app.excluir_titular -------------------------------------------------------------------------------------------

_MARCA_EXCLUIR = f"    DELETE FROM app.pose_ref WHERE sessao_id IN ({_SESSOES});\n"
_TRANSMISSOES = f"    DELETE FROM app.transmissao WHERE sessao_id IN ({_SESSOES});\n"


def _excluir(novo: bool) -> str:
    sql: str = _revisao("20261222_1000-6b1f3e8a2c47_preparacao_ia.py", "senpai_migracao_6b1f3e8a2c47")._excluir(
        novo=True
    )
    if not novo:
        return sql
    assert sql.count(_MARCA_EXCLUIR) == 1
    return sql.replace(_MARCA_EXCLUIR, _TRANSMISSOES + _MARCA_EXCLUIR, 1)


def upgrade() -> None:
    op.create_table(
        "transmissao",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("dojo_id", sa.Uuid(), nullable=False),
        sa.Column("sessao_id", sa.Uuid(), nullable=False),
        sa.Column("criada_por", sa.Uuid(), nullable=False),
        sa.Column("situacao", sa.Text(), server_default=sa.text("'aberta'"), nullable=False),
        sa.Column("video_id", sa.Uuid(), nullable=True),
        sa.Column("pose_id", sa.Uuid(), nullable=True),
        sa.Column("quadros", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("lotes", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("bytes", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("ultimo_quadro", sa.BigInteger(), nullable=True),
        sa.Column("estado", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("inicio_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("descartados", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("pulados", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("conexoes", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "latencias", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
        sa.Column("erro", sa.Text(), nullable=True),
        sa.Column("criada_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("atualizada_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("encerrada_em", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "situacao IN ('aberta', 'concluida', 'cancelada', 'abandonada', 'falhou')",
            name=op.f("ck_transmissao_situacao"),
        ),
        sa.CheckConstraint(
            "quadros >= 0 AND lotes >= 0 AND bytes >= 0 AND descartados >= 0 AND pulados >= 0 AND conexoes >= 0",
            name=op.f("ck_transmissao_contadores"),
        ),
        sa.CheckConstraint("(situacao = 'concluida') = (pose_id IS NOT NULL)", name=op.f("ck_transmissao_pose")),
        sa.CheckConstraint("(situacao = 'falhou') = (erro IS NOT NULL)", name=op.f("ck_transmissao_erro")),
        sa.CheckConstraint("(situacao = 'aberta') = (encerrada_em IS NULL)", name=op.f("ck_transmissao_encerramento")),
        sa.ForeignKeyConstraint(["dojo_id"], ["app.dojo.id"], name=op.f("fk_transmissao_dojo_id")),
        sa.ForeignKeyConstraint(["sessao_id"], ["app.sessao_analise.id"], name=op.f("fk_transmissao_sessao_id")),
        sa.ForeignKeyConstraint(["criada_por"], ["app.usuario.id"], name=op.f("fk_transmissao_criada_por")),
        sa.ForeignKeyConstraint(["video_id"], ["app.video.id"], name=op.f("fk_transmissao_video_id")),
        sa.ForeignKeyConstraint(["pose_id"], ["app.pose_ref.id"], name=op.f("fk_transmissao_pose_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_transmissao")),
        schema=APP,
    )
    for coluna in ("dojo_id", "sessao_id", "criada_por", "video_id", "pose_id"):
        op.create_index(op.f(f"ix_transmissao_{coluna}"), "transmissao", [coluna], unique=False, schema=APP)
    op.execute("ALTER TABLE app.transmissao ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY transmissao_dojo ON app.transmissao "
        f"USING (dojo_id = {_DOJO_ATUAL}) WITH CHECK (dojo_id = {_DOJO_ATUAL})"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON app.transmissao TO {PAPEL_APP}")

    op.execute(_arquivos(novo=True))
    op.execute(_excluir(novo=True))


def downgrade() -> None:
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM app.transmissao) THEN RAISE EXCEPTION "
        "'há transmissões ao vivo: apague-as antes, com aprovação (F08-06a, #223)'; "
        "END IF; END $$"
    )
    op.execute(_excluir(novo=False))
    op.execute(_arquivos(novo=False))
    for coluna in ("pose_id", "video_id", "criada_por", "sessao_id", "dojo_id"):
        op.drop_index(op.f(f"ix_transmissao_{coluna}"), table_name="transmissao", schema=APP)
    op.drop_table("transmissao", schema=APP)
