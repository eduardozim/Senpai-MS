"""Consentimentos, declaração sobre terceiros e responsável pelo menor (F06-07c1, #118; decisões T6, T7 e T9).

- **Conta:** `usuario.situacao` ganha `pendente_responsavel` (menor esperando o responsável) e `suspensa_responsavel`
  (o responsável revogou o consentimento de serviço).
- **Consentimento:** guarda a versão do termo (`versao_termo`, obrigatória) e tem no máximo um vigente por titular,
  dojo e finalidade. O upgrade para se já houver consentimentos: não há versão de termo para eles.
- **Vídeo:** `versao_declaracao_terceiros`, a versão da declaração de que as outras pessoas filmadas autorizaram o
  uso; nula nos vídeos de antes desta revisão.
- **Responsável:** tabela `responsavel`, da conta (sem `dojo_id`, como as da identidade): pedido com o e-mail indicado
  pelo menor, token só como SHA-256, confirmação e encerramento. O `senpai_app` lê, grava e altera; não apaga.
- **`app.dojos_do_menor(menor)`:** SECURITY DEFINER. Devolve os dojos em que o menor tem vínculo ativo, só para quem é
  o responsável confirmado dele; a API declara cada um antes de ler vínculos e consentimentos.

O downgrade para se houver dado que ele perderia (consentimentos, pedidos de responsável, contas nas situações novas
ou vídeos com a declaração): apagá-los antes exige aprovação.

Revision ID: 5e7a9c1d3f40
Revises: 8b2d4f6e1a93
Create Date: 2026-12-16 10:00:00+00:00

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "5e7a9c1d3f40"
down_revision: str | Sequence[str] | None = "8b2d4f6e1a93"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"
PAPEL_APP = "senpai_app"
_SITUACOES_ANTES = "situacao IN ('pendente_email', 'ativa', 'suspensa')"
_SITUACOES = "situacao IN ('pendente_email', 'pendente_responsavel', 'ativa', 'suspensa', 'suspensa_responsavel')"

_SQL_FUNCAO = """
CREATE FUNCTION app.dojos_do_menor(menor uuid) RETURNS SETOF uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
    SELECT v.dojo_id FROM app.vinculo_dojo AS v JOIN app.dojo AS d ON d.id = v.dojo_id
    WHERE v.usuario_id = menor AND v.situacao = 'ativo' AND d.tipo <> 'tecnico_legado'
    AND EXISTS (
        SELECT 1 FROM app.responsavel AS r
        WHERE r.menor_id = menor AND r.responsavel_id = app.usuario_atual()
        AND r.confirmado_em IS NOT NULL AND r.encerrado_em IS NULL
    )
$$;
"""


def upgrade() -> None:
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM app.consentimento) THEN RAISE EXCEPTION "
        "'há consentimentos sem versão de termo: revise-os antes, com aprovação (F06-07c1, T6)'; END IF; END $$"
    )
    op.drop_constraint(op.f("ck_usuario_situacao"), "usuario", schema=APP, type_="check")
    op.create_check_constraint(op.f("ck_usuario_situacao"), "usuario", _SITUACOES, schema=APP)

    op.add_column("consentimento", sa.Column("versao_termo", sa.Text(), nullable=False), schema=APP)
    op.create_check_constraint(
        op.f("ck_consentimento_versao_termo"), "consentimento", "length(versao_termo) BETWEEN 1 AND 40", schema=APP
    )
    op.create_check_constraint(
        op.f("ck_consentimento_responsavel"),
        "consentimento",
        "responsavel_id IS NULL OR responsavel_id <> titular_id",
        schema=APP,
    )
    op.create_index(
        "uq_consentimento_vigente",
        "consentimento",
        ["titular_id", "dojo_id", "finalidade"],
        unique=True,
        schema=APP,
        postgresql_where=sa.text("revogado_em IS NULL"),
    )

    op.add_column("video", sa.Column("versao_declaracao_terceiros", sa.Text(), nullable=True), schema=APP)

    op.create_table(
        "responsavel",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("menor_id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("token_sha256", sa.Text(), nullable=True),
        sa.Column("expira_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("responsavel_id", sa.Uuid(), nullable=True),
        sa.Column("confirmado_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("encerrado_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("criado_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("token_sha256 ~ '^[0-9a-f]{64}$'", name=op.f("ck_responsavel_token_sha256_hex")),
        sa.CheckConstraint("email = lower(email)", name=op.f("ck_responsavel_email_minusculo")),
        sa.CheckConstraint("(token_sha256 IS NULL) = (expira_em IS NULL)", name=op.f("ck_responsavel_token_completo")),
        sa.CheckConstraint(
            "(confirmado_em IS NULL) = (responsavel_id IS NULL)", name=op.f("ck_responsavel_confirmacao_completa")
        ),
        sa.CheckConstraint(
            "responsavel_id IS NULL OR responsavel_id <> menor_id", name=op.f("ck_responsavel_outra_conta")
        ),
        sa.CheckConstraint("encerrado_em IS NULL OR encerrado_em >= criado_em", name=op.f("ck_responsavel_periodo")),
        sa.ForeignKeyConstraint(["menor_id"], ["app.usuario.id"], name=op.f("fk_responsavel_menor_id")),
        sa.ForeignKeyConstraint(["responsavel_id"], ["app.usuario.id"], name=op.f("fk_responsavel_responsavel_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_responsavel")),
        sa.UniqueConstraint("token_sha256", name=op.f("uq_responsavel_token_sha256")),
        schema=APP,
    )
    op.create_index(op.f("ix_responsavel_menor_id"), "responsavel", ["menor_id"], unique=False, schema=APP)
    op.create_index(op.f("ix_responsavel_responsavel_id"), "responsavel", ["responsavel_id"], unique=False, schema=APP)
    op.create_index(
        "uq_responsavel_vigente",
        "responsavel",
        ["menor_id"],
        unique=True,
        schema=APP,
        postgresql_where=sa.text("encerrado_em IS NULL"),
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON app.responsavel TO {PAPEL_APP}")

    op.execute(_SQL_FUNCAO)
    op.execute("REVOKE ALL ON FUNCTION app.dojos_do_menor(uuid) FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION app.dojos_do_menor(uuid) TO {PAPEL_APP}")


def downgrade() -> None:
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM app.consentimento) OR EXISTS (SELECT 1 FROM app.responsavel) "
        "OR EXISTS (SELECT 1 FROM app.usuario WHERE situacao IN ('pendente_responsavel', 'suspensa_responsavel')) "
        "OR EXISTS (SELECT 1 FROM app.video WHERE versao_declaracao_terceiros IS NOT NULL) THEN RAISE EXCEPTION "
        "'há consentimentos, responsáveis, contas de menores ou declarações de vídeo: apague-os antes, com aprovação "
        "(F06-07c1, T6 e T7)'; END IF; END $$"
    )
    op.execute("DROP FUNCTION app.dojos_do_menor(uuid)")
    op.drop_index("uq_responsavel_vigente", table_name="responsavel", schema=APP)
    op.drop_index(op.f("ix_responsavel_responsavel_id"), table_name="responsavel", schema=APP)
    op.drop_index(op.f("ix_responsavel_menor_id"), table_name="responsavel", schema=APP)
    op.drop_table("responsavel", schema=APP)
    op.drop_column("video", "versao_declaracao_terceiros", schema=APP)
    op.drop_index("uq_consentimento_vigente", table_name="consentimento", schema=APP)
    op.drop_constraint(op.f("ck_consentimento_responsavel"), "consentimento", schema=APP, type_="check")
    op.drop_constraint(op.f("ck_consentimento_versao_termo"), "consentimento", schema=APP, type_="check")
    op.drop_column("consentimento", "versao_termo", schema=APP)
    op.drop_constraint(op.f("ck_usuario_situacao"), "usuario", schema=APP, type_="check")
    op.create_check_constraint(op.f("ck_usuario_situacao"), "usuario", _SITUACOES_ANTES, schema=APP)
