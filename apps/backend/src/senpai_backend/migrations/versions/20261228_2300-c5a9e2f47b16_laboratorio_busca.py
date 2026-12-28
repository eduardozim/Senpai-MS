"""Laboratório de IA: busca de vídeos na internet (F09 entrega 2, #299; decisões LH1 a LH5, LI1 a LI10 e LJ1 a LJ7).

- **Sete tabelas**, todas sem dojo: canais, buscas, vídeos encontrados, chave do coletor, conta de download, ajustes e
  regulamentos. O RLS só deixa o administrador da plataforma ler e gravar.
- **Permissões por coluna:** o `senpai_app` só altera o que muda com o uso. Apaga vídeos encontrados, a conta de download
  e o canal colado que já era conhecido; o resto fica.
- **`app.coletor_da_chave`:** recebe o SHA-256 da chave e devolve o coletor e quem a criou, só enquanto ela vale. É o que
  permite ao coletor se apresentar antes de haver um usuário no contexto do RLS.

O downgrade para se houver canais: apagá-los antes exige aprovação.

Revision ID: c5a9e2f47b16
Revises: b2f6d8a41e73
Create Date: 2026-12-28 23:00:00+00:00

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c5a9e2f47b16"
down_revision: str | Sequence[str] | None = "b2f6d8a41e73"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"
PAPEL_APP = "senpai_app"
_ADMIN = "EXISTS (SELECT 1 FROM app.administrador_plataforma AS a WHERE a.usuario_id = (SELECT app.usuario_atual()))"
# Tabela -> colunas que o `senpai_app` altera.
TABELAS = {
    "lab_canal": "youtube_id, apelido, nome, situacao, fonte_id, decidido_em, decidido_por",
    "lab_busca": "situacao, aviso, canais_novos, videos_novos, baixados, iniciada_em, encerrada_em",
    "lab_candidato": "situacao, falha",
    "lab_coletor": "usada_em, cancelada_em",
    "lab_conta": "cookies, situacao, situacao_em, enviada_por, enviada_em",
    "lab_ajuste": "consultas, resultados, videos_por_rodada, duracao_maxima_min, limite_gb, reserva_gb",
    "lab_regulamento": "sha256, tamanho_bytes, conferido_em, mudou_em",
}
_SQL_COLETOR = """
CREATE FUNCTION app.coletor_da_chave(resumo text) RETURNS TABLE (coletor_id uuid, usuario_id uuid)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$ SELECT c.id, c.criada_por FROM app.lab_coletor AS c WHERE c.chave_sha256 = resumo AND c.cancelada_em IS NULL $$
"""


def upgrade() -> None:
    op.create_table(
        "lab_canal",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("youtube_id", sa.Text(), nullable=True),
        sa.Column("apelido", sa.Text(), nullable=True),
        sa.Column("nome", sa.Text(), nullable=False),
        sa.Column("situacao", sa.Text(), server_default=sa.text("'aguardando'"), nullable=False),
        sa.Column("fonte_id", sa.Uuid(), nullable=True),
        sa.Column("encontrado_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("decidido_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decidido_por", sa.Uuid(), nullable=True),
        sa.CheckConstraint("(situacao = 'aguardando') = (decidido_em IS NULL)", name=op.f("ck_lab_canal_decisao")),
        sa.CheckConstraint("situacao <> 'autorizado' OR fonte_id IS NOT NULL", name=op.f("ck_lab_canal_autorizacao")),
        sa.CheckConstraint("situacao IN ('aguardando', 'autorizado', 'rejeitado')", name=op.f("ck_lab_canal_situacao")),
        sa.CheckConstraint("youtube_id ~ '^UC[A-Za-z0-9_-]{22}$'", name=op.f("ck_lab_canal_youtube_id")),
        sa.CheckConstraint("(decidido_em IS NULL) = (decidido_por IS NULL)", name=op.f("ck_lab_canal_decisor")),
        sa.CheckConstraint("length(apelido) BETWEEN 2 AND 100", name=op.f("ck_lab_canal_apelido")),
        sa.CheckConstraint("length(nome) BETWEEN 1 AND 200", name=op.f("ck_lab_canal_nome")),
        sa.CheckConstraint("youtube_id IS NOT NULL OR apelido IS NOT NULL", name=op.f("ck_lab_canal_identificacao")),
        sa.ForeignKeyConstraint(["decidido_por"], ["app.usuario.id"], name=op.f("fk_lab_canal_decidido_por")),
        sa.ForeignKeyConstraint(["fonte_id"], ["app.lab_fonte.id"], name=op.f("fk_lab_canal_fonte_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_canal")),
        sa.UniqueConstraint("apelido", name=op.f("uq_lab_canal_apelido")),
        sa.UniqueConstraint("fonte_id", name=op.f("uq_lab_canal_fonte_id")),
        sa.UniqueConstraint("youtube_id", name=op.f("uq_lab_canal_youtube_id")),
        schema=APP,
    )
    op.create_table(
        "lab_busca",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("situacao", sa.Text(), server_default=sa.text("'pedida'"), nullable=False),
        sa.Column("aviso", sa.Text(), nullable=True),
        sa.Column("canais_novos", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("videos_novos", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("baixados", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("pedida_por", sa.Uuid(), nullable=False),
        sa.Column("pedida_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("iniciada_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("encerrada_em", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(situacao IN ('pedida', 'andando')) = (encerrada_em IS NULL)", name=op.f("ck_lab_busca_encerramento")
        ),
        sa.CheckConstraint(
            "aviso IN ('youtube-recusou', 'sem-espaco', 'limite-da-pasta', 'sem-conexao', 'outro')",
            name=op.f("ck_lab_busca_aviso"),
        ),
        sa.CheckConstraint(
            "situacao IN ('pedida', 'andando', 'concluida', 'interrompida', 'cancelada')",
            name=op.f("ck_lab_busca_situacao"),
        ),
        sa.CheckConstraint(
            "canais_novos >= 0 AND videos_novos >= 0 AND baixados >= 0", name=op.f("ck_lab_busca_contagens")
        ),
        sa.ForeignKeyConstraint(["pedida_por"], ["app.usuario.id"], name=op.f("fk_lab_busca_pedida_por")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_busca")),
        schema=APP,
    )
    op.create_index(
        "uq_lab_busca_aberta",
        "lab_busca",
        [sa.literal_column("(true)")],
        unique=True,
        schema=APP,
        postgresql_where=sa.text("situacao IN ('pedida', 'andando')"),
    )
    op.create_table(
        "lab_candidato",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("canal_id", sa.Uuid(), nullable=False),
        sa.Column("youtube_id", sa.Text(), nullable=False),
        sa.Column("titulo", sa.Text(), nullable=False),
        sa.Column("duracao_s", sa.Integer(), nullable=True),
        sa.Column("situacao", sa.Text(), server_default=sa.text("'novo'"), nullable=False),
        sa.Column("falha", sa.Text(), nullable=True),
        sa.Column("encontrado_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("(situacao = 'falhou') = (falha IS NOT NULL)", name=op.f("ck_lab_candidato_falha_situacao")),
        sa.CheckConstraint(
            "falha IN ('longo', 'indisponivel', 'sem-formato', 'outro')", name=op.f("ck_lab_candidato_falha")
        ),
        sa.CheckConstraint("situacao IN ('novo', 'baixado', 'falhou')", name=op.f("ck_lab_candidato_situacao")),
        sa.CheckConstraint("youtube_id ~ '^[A-Za-z0-9_-]{11}$'", name=op.f("ck_lab_candidato_youtube_id")),
        sa.CheckConstraint("duracao_s > 0", name=op.f("ck_lab_candidato_duracao")),
        sa.CheckConstraint("length(titulo) BETWEEN 1 AND 300", name=op.f("ck_lab_candidato_titulo")),
        sa.ForeignKeyConstraint(["canal_id"], ["app.lab_canal.id"], name=op.f("fk_lab_candidato_canal_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_candidato")),
        sa.UniqueConstraint("youtube_id", name=op.f("uq_lab_candidato_youtube_id")),
        schema=APP,
    )
    op.create_index(op.f("ix_lab_candidato_canal_id"), "lab_candidato", ["canal_id"], unique=False, schema=APP)
    op.create_table(
        "lab_coletor",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("chave_sha256", sa.Text(), nullable=False),
        sa.Column("criada_por", sa.Uuid(), nullable=False),
        sa.Column("criada_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("usada_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelada_em", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("chave_sha256 ~ '^[0-9a-f]{64}$'", name=op.f("ck_lab_coletor_chave_sha256_hex")),
        sa.ForeignKeyConstraint(["criada_por"], ["app.usuario.id"], name=op.f("fk_lab_coletor_criada_por")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_coletor")),
        sa.UniqueConstraint("chave_sha256", name=op.f("uq_lab_coletor_chave_sha256")),
        schema=APP,
    )
    op.create_index(
        "uq_lab_coletor_ativo",
        "lab_coletor",
        [sa.literal_column("(true)")],
        unique=True,
        schema=APP,
        postgresql_where=sa.text("cancelada_em IS NULL"),
    )
    op.create_table(
        "lab_conta",
        sa.Column("id", sa.SmallInteger(), autoincrement=False, nullable=False),
        sa.Column("cookies", sa.LargeBinary(), nullable=False),
        sa.Column("situacao", sa.Text(), server_default=sa.text("'nao-testada'"), nullable=False),
        sa.Column("situacao_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("enviada_por", sa.Uuid(), nullable=False),
        sa.Column("enviada_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "situacao IN ('nao-testada', 'funcionando', 'recusada')", name=op.f("ck_lab_conta_situacao")
        ),
        sa.CheckConstraint("id = 1", name=op.f("ck_lab_conta_linha_unica")),
        sa.ForeignKeyConstraint(["enviada_por"], ["app.usuario.id"], name=op.f("fk_lab_conta_enviada_por")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_conta")),
        schema=APP,
    )
    op.create_table(
        "lab_ajuste",
        sa.Column("id", sa.SmallInteger(), autoincrement=False, nullable=False),
        sa.Column("consultas", sa.ARRAY(sa.Text()), nullable=False),
        sa.Column("resultados", sa.Integer(), nullable=False),
        sa.Column("videos_por_rodada", sa.Integer(), nullable=False),
        sa.Column("duracao_maxima_min", sa.Integer(), nullable=False),
        sa.Column("limite_gb", sa.Integer(), nullable=False),
        sa.Column("reserva_gb", sa.Integer(), nullable=False),
        sa.CheckConstraint("cardinality(consultas) BETWEEN 1 AND 50", name=op.f("ck_lab_ajuste_consultas")),
        sa.CheckConstraint("duracao_maxima_min BETWEEN 1 AND 240", name=op.f("ck_lab_ajuste_duracao_maxima_min")),
        sa.CheckConstraint("id = 1", name=op.f("ck_lab_ajuste_linha_unica")),
        sa.CheckConstraint("limite_gb BETWEEN 1 AND 2000", name=op.f("ck_lab_ajuste_limite_gb")),
        sa.CheckConstraint("reserva_gb BETWEEN 5 AND 2000", name=op.f("ck_lab_ajuste_reserva_gb")),
        sa.CheckConstraint("resultados BETWEEN 1 AND 50", name=op.f("ck_lab_ajuste_resultados")),
        sa.CheckConstraint("videos_por_rodada BETWEEN 1 AND 50", name=op.f("ck_lab_ajuste_videos_por_rodada")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lab_ajuste")),
        schema=APP,
    )
    op.create_table(
        "lab_regulamento",
        sa.Column("codigo", sa.Text(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("tamanho_bytes", sa.BigInteger(), nullable=False),
        sa.Column("conferido_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("mudou_em", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "codigo IN ('fik-regras-2021', 'fik-revisao-2023', 'fik-manual-2025')",
            name=op.f("ck_lab_regulamento_codigo"),
        ),
        sa.CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name=op.f("ck_lab_regulamento_sha256_hex")),
        sa.CheckConstraint("tamanho_bytes > 0", name=op.f("ck_lab_regulamento_tamanho")),
        sa.PrimaryKeyConstraint("codigo", name=op.f("pk_lab_regulamento")),
        schema=APP,
    )

    for tabela, colunas in TABELAS.items():
        op.execute(f"ALTER TABLE app.{tabela} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY {tabela}_admin ON app.{tabela} USING ({_ADMIN}) WITH CHECK ({_ADMIN})")
        op.execute(f"GRANT SELECT, INSERT, UPDATE ({colunas}) ON app.{tabela} TO {PAPEL_APP}")
    op.execute(f"GRANT DELETE ON app.lab_canal, app.lab_candidato, app.lab_conta TO {PAPEL_APP}")

    op.execute(_SQL_COLETOR)
    op.execute("REVOKE ALL ON FUNCTION app.coletor_da_chave(text) FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION app.coletor_da_chave(text) TO {PAPEL_APP}")


def downgrade() -> None:
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM app.lab_canal) THEN RAISE EXCEPTION "
        "'há canais no laboratório: apague-os antes, com aprovação (F09, #299)'; "
        "END IF; END $$"
    )
    op.execute("DROP FUNCTION app.coletor_da_chave(text)")
    for tabela in ("lab_candidato", "lab_canal", *(t for t in TABELAS if t not in ("lab_candidato", "lab_canal"))):
        op.drop_table(tabela, schema=APP)
