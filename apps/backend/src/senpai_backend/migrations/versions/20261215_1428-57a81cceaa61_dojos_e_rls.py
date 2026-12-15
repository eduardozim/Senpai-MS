"""Dojos, convites, administrador da plataforma, usuário de banco da aplicação e RLS (F06-04, #110).

- **Papéis** (Q1): `administrador` sai dos papéis de vínculo e vira `administrador_plataforma`. A revisão para se
  houver vínculo com esse papel.
- **Vínculos** (Q7): um só dojo ativo por kendoca e um vínculo vigente por usuário, dojo e papel.
- **Convites** (Q6): tabela `convite`, com o token guardado só como SHA-256.
- **Usuário da aplicação** (Q2): papel `senpai_app`, criado sem login; a senha vem da linha de comando
  (`python -m senpai_backend banco senha-app`). O papel vale para todo o servidor PostgreSQL: se já existir, é
  reaproveitado. Ele lê, grava e altera as tabelas do `app`; apaga só `limite_tentativa`; na `auditoria`, só lê e
  grava. Não tem acesso ao schema `legado` nem a DDL.
- **Contexto** (Q3): cada transação da API declara `senpai.usuario_id` e `senpai.dojo_id`. `app.dojo_atual()`
  devolve o dojo declarado, ou nulo se ele for o dojo técnico do legado. Sem contexto, nenhuma linha aparece.
- **Políticas** (Q4): as tabelas com `dojo_id` e a `dojo` têm RLS. O dono (`senpai`) não é afetado: migrações e
  importação do legado continuam com ele, sem `FORCE ROW LEVEL SECURITY`.

O downgrade remove as políticas, as funções, as permissões, os convites e os administradores, e tenta remover o
papel `senpai_app` (fica, com um aviso, se outro banco do servidor ainda depender dele). Só com aprovação.

Revision ID: 57a81cceaa61
Revises: 087507b56aad
Create Date: 2026-12-15 14:28:00+00:00

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "57a81cceaa61"
down_revision: str | Sequence[str] | None = "087507b56aad"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"
PAPEL_APP = "senpai_app"

# Tabelas de conteúdo de dojo: política única, `dojo_id = app.dojo_atual()`.
CONTEUDO = (
    "convite",
    "sessao_analise",
    "consentimento",
    "video",
    "analise",
    "pose_ref",
    "features_ref",
    "evento",
    "avaliacao",
    "revisao",
)
# Leitura, gravação e alteração. `limite_tentativa` também apaga (identidade, F06-03).
LEITURA_ESCRITA = (
    "dojo",
    "usuario",
    "vinculo_dojo",
    *CONTEUDO,
    "credencial",
    "codigo_recuperacao",
    "sessao_usuario",
    "token_uso_unico",
    "limite_tentativa",
)
SO_LEITURA = ("perfil_regra_versao", "administrador_plataforma")

FUNCOES = (
    "usuario_atual()",
    "dojo_declarado()",
    "dojo_atual()",
    "dojos_do_usuario()",
    "dojo_do_convite(text)",
)

_DOJO_ATUAL = "(SELECT app.dojo_atual())"

_SQL_FUNCOES = """
CREATE FUNCTION app.usuario_atual() RETURNS uuid
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp
AS $$ SELECT nullif(current_setting('senpai.usuario_id', true), '')::uuid $$;

CREATE FUNCTION app.dojo_declarado() RETURNS uuid
LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp
AS $$ SELECT nullif(current_setting('senpai.dojo_id', true), '')::uuid $$;

-- SECURITY DEFINER: lê a tabela `dojo` sem RLS, para fechar o dojo técnico do legado também no banco.
CREATE FUNCTION app.dojo_atual() RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
    SELECT d.id FROM app.dojo AS d
    WHERE d.id = app.dojo_declarado() AND d.tipo <> 'tecnico_legado'
$$;

-- Os dojos em que o usuário do contexto tem vínculo ativo: ele vê o próprio dojo sem declarar o contexto.
CREATE FUNCTION app.dojos_do_usuario() RETURNS SETOF uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
    SELECT v.dojo_id FROM app.vinculo_dojo AS v JOIN app.dojo AS d ON d.id = v.dojo_id
    WHERE v.usuario_id = app.usuario_atual() AND v.situacao = 'ativo' AND d.tipo <> 'tecnico_legado'
$$;

-- O token de um convite não diz o dojo. Esta função devolve só o dojo, para a API declarar o contexto.
CREATE FUNCTION app.dojo_do_convite(resumo text) RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
    SELECT c.dojo_id FROM app.convite AS c JOIN app.dojo AS d ON d.id = c.dojo_id
    WHERE c.token_sha256 = resumo AND d.tipo <> 'tecnico_legado'
$$;
"""


def _tabelas_e_indices() -> None:
    op.execute(
        "DO $$ BEGIN "
        "IF EXISTS (SELECT 1 FROM app.vinculo_dojo WHERE papel = 'administrador') THEN "
        "RAISE EXCEPTION 'há vínculos com o papel administrador: migre-os antes (F06-04, Q1)'; "
        "END IF; END $$"
    )
    op.drop_constraint(op.f("ck_vinculo_dojo_papel"), "vinculo_dojo", schema=APP, type_="check")
    op.create_check_constraint(
        op.f("ck_vinculo_dojo_papel"), "vinculo_dojo", "papel IN ('gestor', 'professor', 'kendoca')", schema=APP
    )
    op.create_index(
        "uq_vinculo_dojo_kendoca_ativo",
        "vinculo_dojo",
        ["usuario_id"],
        unique=True,
        schema=APP,
        postgresql_where=sa.text("papel = 'kendoca' AND situacao = 'ativo'"),
    )
    op.create_index(
        "uq_vinculo_dojo_papel_vigente",
        "vinculo_dojo",
        ["usuario_id", "dojo_id", "papel"],
        unique=True,
        schema=APP,
        postgresql_where=sa.text("situacao IN ('pendente', 'ativo')"),
    )
    op.create_table(
        "administrador_plataforma",
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("concedido_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["usuario_id"], ["app.usuario.id"], name=op.f("fk_administrador_plataforma_usuario_id")
        ),
        sa.PrimaryKeyConstraint("usuario_id", name=op.f("pk_administrador_plataforma")),
        schema=APP,
    )
    op.create_table(
        "convite",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("dojo_id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("papel", sa.Text(), nullable=False),
        sa.Column("token_sha256", sa.Text(), nullable=False),
        sa.Column("criado_por", sa.Uuid(), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("expira_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("aceito_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("aceito_por", sa.Uuid(), nullable=True),
        sa.Column("revogado_em", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("(aceito_em IS NULL) = (aceito_por IS NULL)", name=op.f("ck_convite_aceite_completo")),
        sa.CheckConstraint("aceito_em IS NULL OR revogado_em IS NULL", name=op.f("ck_convite_aceito_ou_revogado")),
        sa.CheckConstraint("email = lower(email)", name=op.f("ck_convite_email_minusculo")),
        sa.CheckConstraint("expira_em > criado_em", name=op.f("ck_convite_validade")),
        sa.CheckConstraint("papel IN ('gestor', 'professor', 'kendoca')", name=op.f("ck_convite_papel")),
        sa.CheckConstraint("token_sha256 ~ '^[0-9a-f]{64}$'", name=op.f("ck_convite_token_sha256_hex")),
        sa.ForeignKeyConstraint(["aceito_por"], ["app.usuario.id"], name=op.f("fk_convite_aceito_por")),
        sa.ForeignKeyConstraint(["criado_por"], ["app.usuario.id"], name=op.f("fk_convite_criado_por")),
        sa.ForeignKeyConstraint(["dojo_id"], ["app.dojo.id"], name=op.f("fk_convite_dojo_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_convite")),
        sa.UniqueConstraint("token_sha256", name=op.f("uq_convite_token_sha256")),
        schema=APP,
    )
    op.create_index(op.f("ix_convite_dojo_id"), "convite", ["dojo_id"], unique=False, schema=APP)


def _papel_e_permissoes() -> None:
    op.execute(
        "DO $$ BEGIN "
        f"IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = '{PAPEL_APP}') THEN "
        f"CREATE ROLE {PAPEL_APP} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; "
        "END IF; END $$"
    )
    op.execute(f"GRANT USAGE ON SCHEMA app TO {PAPEL_APP}")
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON {', '.join(f'app.{t}' for t in LEITURA_ESCRITA)} TO {PAPEL_APP}")
    op.execute(f"GRANT DELETE ON app.limite_tentativa TO {PAPEL_APP}")
    op.execute(f"GRANT SELECT ON {', '.join(f'app.{t}' for t in SO_LEITURA)} TO {PAPEL_APP}")
    op.execute(f"GRANT SELECT, INSERT ON app.auditoria TO {PAPEL_APP}")
    # O /ready confere a revisão do esquema.
    op.execute(f"GRANT SELECT ON alembic_version TO {PAPEL_APP}")


def _funcoes_e_politicas() -> None:
    op.execute(_SQL_FUNCOES)
    for funcao in FUNCOES:
        op.execute(f"REVOKE ALL ON FUNCTION app.{funcao} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION app.{funcao} TO {PAPEL_APP}")

    op.execute("ALTER TABLE app.dojo ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY dojo_leitura ON app.dojo FOR SELECT USING ("
        "(id = (SELECT app.dojo_declarado()) AND tipo <> 'tecnico_legado') "
        "OR id IN (SELECT app.dojos_do_usuario()))"
    )
    op.execute(
        "CREATE POLICY dojo_criacao ON app.dojo FOR INSERT "
        "WITH CHECK (id = (SELECT app.dojo_declarado()) AND tipo = 'real')"
    )
    op.execute(
        f"CREATE POLICY dojo_alteracao ON app.dojo FOR UPDATE USING (id = {_DOJO_ATUAL}) "
        f"WITH CHECK (id = {_DOJO_ATUAL} AND tipo = 'real')"
    )

    op.execute("ALTER TABLE app.vinculo_dojo ENABLE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY vinculo_leitura ON app.vinculo_dojo FOR SELECT "
        f"USING (dojo_id = {_DOJO_ATUAL} OR usuario_id = (SELECT app.usuario_atual()))"
    )
    op.execute(f"CREATE POLICY vinculo_criacao ON app.vinculo_dojo FOR INSERT WITH CHECK (dojo_id = {_DOJO_ATUAL})")
    op.execute(
        f"CREATE POLICY vinculo_alteracao ON app.vinculo_dojo FOR UPDATE "
        f"USING (dojo_id = {_DOJO_ATUAL}) WITH CHECK (dojo_id = {_DOJO_ATUAL})"
    )

    op.execute("ALTER TABLE app.auditoria ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY auditoria_leitura ON app.auditoria FOR SELECT USING (dojo_id = {_DOJO_ATUAL})")
    op.execute(
        "CREATE POLICY auditoria_gravacao ON app.auditoria FOR INSERT "
        f"WITH CHECK (dojo_id IS NULL OR dojo_id = {_DOJO_ATUAL})"
    )

    for tabela in CONTEUDO:
        op.execute(f"ALTER TABLE app.{tabela} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {tabela}_dojo ON app.{tabela} "
            f"USING (dojo_id = {_DOJO_ATUAL}) WITH CHECK (dojo_id = {_DOJO_ATUAL})"
        )


def upgrade() -> None:
    _tabelas_e_indices()
    _papel_e_permissoes()
    _funcoes_e_politicas()


def downgrade() -> None:
    for tabela in CONTEUDO:
        op.execute(f"DROP POLICY {tabela}_dojo ON app.{tabela}")
        op.execute(f"ALTER TABLE app.{tabela} DISABLE ROW LEVEL SECURITY")
    for politica, tabela in (
        ("auditoria_leitura", "auditoria"),
        ("auditoria_gravacao", "auditoria"),
        ("vinculo_leitura", "vinculo_dojo"),
        ("vinculo_criacao", "vinculo_dojo"),
        ("vinculo_alteracao", "vinculo_dojo"),
        ("dojo_leitura", "dojo"),
        ("dojo_criacao", "dojo"),
        ("dojo_alteracao", "dojo"),
    ):
        op.execute(f"DROP POLICY {politica} ON app.{tabela}")
    for tabela in ("auditoria", "vinculo_dojo", "dojo"):
        op.execute(f"ALTER TABLE app.{tabela} DISABLE ROW LEVEL SECURITY")
    for funcao in reversed(FUNCOES):
        op.execute(f"DROP FUNCTION app.{funcao}")

    # Tira as permissões deste banco; o papel só cai se nenhum outro banco do servidor depender dele.
    op.execute(f"DROP OWNED BY {PAPEL_APP}")
    op.execute(
        "DO $$ BEGIN "
        f"DROP ROLE {PAPEL_APP}; "
        "EXCEPTION WHEN dependent_objects_still_exist THEN "
        f"RAISE NOTICE 'papel {PAPEL_APP} mantido: outro banco do servidor ainda depende dele'; "
        "END $$"
    )

    op.drop_index(op.f("ix_convite_dojo_id"), table_name="convite", schema=APP)
    op.drop_table("convite", schema=APP)
    op.drop_table("administrador_plataforma", schema=APP)
    op.drop_index("uq_vinculo_dojo_papel_vigente", table_name="vinculo_dojo", schema=APP)
    op.drop_index("uq_vinculo_dojo_kendoca_ativo", table_name="vinculo_dojo", schema=APP)
    op.drop_constraint(op.f("ck_vinculo_dojo_papel"), "vinculo_dojo", schema=APP, type_="check")
    op.create_check_constraint(
        op.f("ck_vinculo_dojo_papel"),
        "vinculo_dojo",
        "papel IN ('administrador', 'gestor', 'professor', 'kendoca')",
        schema=APP,
    )
