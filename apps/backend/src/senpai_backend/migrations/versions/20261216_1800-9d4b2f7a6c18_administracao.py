"""Administração da plataforma e menor sem responsável (F06-08b, #126; decisões U7, U8 e V1 a V7).

- **Suspensão:** tabela `suspensao`, da conta (sem RLS, como as da identidade): quem foi suspenso, o motivo (lista
  fechada, sem texto livre), quem suspendeu e quando, e quem reativou e quando. `suspensa_por` nulo quer dizer
  linha de comando. Uma suspensão aberta por conta. O `senpai_app` lê, grava e altera; não apaga.
- **`app.dojos_da_plataforma(antes, antes_id, limite, agora)`** (SECURITY DEFINER; o RLS por dojo não mostra os
  outros dojos): metadados de cada dojo real, com as contagens de membros ativos por papel e de convites pendentes,
  sem nomes nem e-mails. Só para o administrador da plataforma (`app.usuario_atual()`).
- **`app.excluir_titular`:** passa a suspender (`suspensa_responsavel`, com as sessões encerradas e a auditoria
  `privacidade.conta_suspensa`) o menor cujo vínculo ou pedido com o titular estava em aberto (U8, V7), e apaga as
  suspensões do titular. O corpo é o da revisão `7c2e4a9b1d60`, com esses dois trechos a mais.

O downgrade para se houver suspensões registradas: apagá-las antes exige aprovação.

Revision ID: 9d4b2f7a6c18
Revises: 7c2e4a9b1d60
Create Date: 2026-12-16 18:00:00+00:00

"""

from __future__ import annotations

import importlib.util
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

import sqlalchemy as sa
from alembic import op

revision: str = "9d4b2f7a6c18"
down_revision: str | Sequence[str] | None = "7c2e4a9b1d60"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"
PAPEL_APP = "senpai_app"
MOTIVOS = "motivo IN ('seguranca', 'uso_indevido', 'pedido_do_titular')"


def _anterior() -> ModuleType:
    """A revisão anterior, de onde vem o corpo de `app.excluir_titular` (as migrações não mudam depois de aplicadas)."""
    caminho = Path(__file__).with_name("20261216_1400-7c2e4a9b1d60_exportacao_e_exclusao.py")
    spec = importlib.util.spec_from_file_location("senpai_migracao_7c2e4a9b1d60", caminho)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


_MARCA_RESPONSAVEL = "    -- Responsável: o pedido do menor some;"
_MENORES = """    -- Menor cujo vínculo ou pedido com o titular estava em aberto: fica sem responsável (F06-08b, U8).
    FOR menor IN
        SELECT r.menor_id FROM app.responsavel AS r JOIN app.usuario AS u ON u.id = r.menor_id
        WHERE r.responsavel_id = titular AND r.encerrado_em IS NULL
        AND u.situacao IN ('ativa', 'pendente_responsavel')
        FOR UPDATE OF u
    LOOP
        UPDATE app.usuario SET situacao = 'suspensa_responsavel', atualizado_em = agora WHERE id = menor;
        UPDATE app.sessao_usuario SET revogada_em = agora WHERE usuario_id = menor AND revogada_em IS NULL;
        INSERT INTO app.auditoria (acao, alvo_tipo, alvo_id, em)
        VALUES ('privacidade.conta_suspensa', 'usuario', menor, agora);
    END LOOP;

"""
_MARCA_IDENTIDADE = "    DELETE FROM app.administrador_plataforma WHERE usuario_id = titular;\n"
_SUSPENSOES = "    DELETE FROM app.suspensao WHERE usuario_id = titular;\n"


def _excluir(anterior: str, novo: bool) -> str:
    sql = anterior.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)
    if not novo:
        return sql
    assert sql.count(_MARCA_RESPONSAVEL) == 1 and sql.count(_MARCA_IDENTIDADE) == 1
    sql = sql.replace("    endereco text;\n", "    endereco text;\n    menor uuid;\n", 1)
    sql = sql.replace(_MARCA_RESPONSAVEL, _MENORES + _MARCA_RESPONSAVEL, 1)
    return sql.replace(_MARCA_IDENTIDADE, _MARCA_IDENTIDADE + _SUSPENSOES, 1)


_SQL_DOJOS = """
CREATE FUNCTION app.dojos_da_plataforma(antes timestamptz, antes_id uuid, limite integer, agora timestamptz)
RETURNS TABLE (
    id uuid, nome text, criado_em timestamptz, gestores bigint, professores bigint, kendocas bigint,
    convites_pendentes bigint
)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM app.administrador_plataforma AS a WHERE a.usuario_id = app.usuario_atual()) THEN
        RAISE EXCEPTION 'dojos_da_plataforma: só o administrador da plataforma' USING ERRCODE = '42501';
    END IF;
    RETURN QUERY
    SELECT d.id, d.nome, d.criado_em,
        (SELECT count(*) FROM app.vinculo_dojo AS v
         WHERE v.dojo_id = d.id AND v.situacao = 'ativo' AND v.papel = 'gestor'),
        (SELECT count(*) FROM app.vinculo_dojo AS v
         WHERE v.dojo_id = d.id AND v.situacao = 'ativo' AND v.papel = 'professor'),
        (SELECT count(*) FROM app.vinculo_dojo AS v
         WHERE v.dojo_id = d.id AND v.situacao = 'ativo' AND v.papel = 'kendoca'),
        (SELECT count(*) FROM app.convite AS c
         WHERE c.dojo_id = d.id AND c.aceito_em IS NULL AND c.revogado_em IS NULL AND c.expira_em > agora)
    FROM app.dojo AS d
    WHERE d.tipo = 'real' AND (
        antes IS NULL OR d.criado_em < antes OR (d.criado_em = antes AND antes_id IS NOT NULL AND d.id < antes_id)
    )
    ORDER BY d.criado_em DESC, d.id DESC
    LIMIT limite;
END
$$;
"""
_ASSINATURA_DOJOS = "app.dojos_da_plataforma(timestamptz, uuid, integer, timestamptz)"
_ASSINATURA_EXCLUIR = "app.excluir_titular(uuid, timestamptz)"


def upgrade() -> None:
    op.create_table(
        "suspensao",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=False),
        sa.Column("motivo", sa.Text(), nullable=False),
        sa.Column("suspensa_por", sa.Uuid(), nullable=True),
        sa.Column("suspensa_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("reativada_por", sa.Uuid(), nullable=True),
        sa.Column("reativada_em", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(MOTIVOS, name=op.f("ck_suspensao_motivo")),
        sa.CheckConstraint(
            "reativada_em IS NULL OR reativada_em >= suspensa_em", name=op.f("ck_suspensao_reativada_depois")
        ),
        sa.CheckConstraint(
            "reativada_por IS NULL OR reativada_em IS NOT NULL", name=op.f("ck_suspensao_reativacao_completa")
        ),
        sa.ForeignKeyConstraint(["usuario_id"], ["app.usuario.id"], name=op.f("fk_suspensao_usuario_id")),
        sa.ForeignKeyConstraint(["suspensa_por"], ["app.usuario.id"], name=op.f("fk_suspensao_suspensa_por")),
        sa.ForeignKeyConstraint(["reativada_por"], ["app.usuario.id"], name=op.f("fk_suspensao_reativada_por")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_suspensao")),
        schema=APP,
    )
    op.create_index(op.f("ix_suspensao_usuario_id"), "suspensao", ["usuario_id"], unique=False, schema=APP)
    op.create_index(
        "uq_suspensao_aberta",
        "suspensao",
        ["usuario_id"],
        unique=True,
        schema=APP,
        postgresql_where=sa.text("reativada_em IS NULL"),
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON app.suspensao TO {PAPEL_APP}")

    op.execute(_SQL_DOJOS)
    op.execute(f"REVOKE ALL ON FUNCTION {_ASSINATURA_DOJOS} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {_ASSINATURA_DOJOS} TO {PAPEL_APP}")
    op.execute(_excluir(_anterior()._SQL_EXCLUIR, novo=True))


def downgrade() -> None:
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM app.suspensao) THEN RAISE EXCEPTION "
        "'há suspensões registradas: apague-as antes, com aprovação (F06-08b, V3)'; END IF; END $$"
    )
    op.execute(_excluir(_anterior()._SQL_EXCLUIR, novo=False))
    op.execute(f"DROP FUNCTION {_ASSINATURA_DOJOS}")
    op.drop_index("uq_suspensao_aberta", table_name="suspensao", schema=APP)
    op.drop_index(op.f("ix_suspensao_usuario_id"), table_name="suspensao", schema=APP)
    op.drop_table("suspensao", schema=APP)
