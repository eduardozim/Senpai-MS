"""Exportação dos dados e exclusão da conta (F06-07c2, #118; decisões T8 e T10).

- **Conta:** `usuario.situacao` ganha `exclusao_pendente` (pedido feito, cancelável por 7 dias) e `excluida` (dados
  apagados; a linha fica anonimizada, para a auditoria e a autoria de conteúdo de terceiros continuarem válidas).
- **Token:** finalidade `cancelar_exclusao`, o link enviado por e-mail para desistir da exclusão.
- **Fila:** `tarefa` ganha os tipos `exportacao` e `exclusao`, da conta: `dojo_id` nulo e `titular_id` preenchido. A
  política `tarefa_dojo` passa a mostrar a tarefa da conta a quem a pediu e ao titular.
- **Exportação:** tabela `exportacao`, da conta (sem RLS, como as da identidade). O `senpai_app` lê, grava e altera;
  não apaga.
- **Funções** (SECURITY DEFINER; o RLS por dojo não deixa a API ver os outros dojos):
  - `app.dojos_do_titular()`: dojos (fora o técnico do legado) com dados de `app.usuario_atual()`;
  - `app.unico_gestor(titular)`: se o titular é o único gestor ativo de algum dojo (P2);
  - `app.arquivos_do_titular(titular)` e `app.excluir_titular(titular, agora)`: os arquivos a apagar e a exclusão dos
    dados. As duas exigem que o titular seja o usuário declarado, esteja em `exclusao_pendente` e tenha uma tarefa de
    exclusão em execução.

O downgrade para se houver dado que ele perderia (tarefas da conta, exportações, contas nas situações novas ou tokens
de cancelamento): apagá-los antes exige aprovação.

Revision ID: 7c2e4a9b1d60
Revises: 5e7a9c1d3f40
Create Date: 2026-12-16 14:00:00+00:00

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "7c2e4a9b1d60"
down_revision: str | Sequence[str] | None = "5e7a9c1d3f40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"
PAPEL_APP = "senpai_app"
_SITUACOES_ANTES = "situacao IN ('pendente_email', 'pendente_responsavel', 'ativa', 'suspensa', 'suspensa_responsavel')"
_SITUACOES = (
    "situacao IN ('pendente_email', 'pendente_responsavel', 'ativa', 'suspensa', 'suspensa_responsavel', "
    "'exclusao_pendente', 'excluida')"
)
_FINALIDADES_ANTES = "finalidade IN ('confirmacao_email', 'recuperacao')"
_FINALIDADES = "finalidade IN ('confirmacao_email', 'recuperacao', 'cancelar_exclusao')"
_TIPOS_ANTES = "tipo IN ('analise')"
_TIPOS = "tipo IN ('analise', 'exportacao', 'exclusao')"
_RESULTADO_ANTES = "(situacao = 'concluida') = (analise_id IS NOT NULL)"
_RESULTADO = (
    "(tipo = 'analise' AND (situacao = 'concluida') = (analise_id IS NOT NULL)) "
    "OR (tipo <> 'analise' AND analise_id IS NULL)"
)
_DOJO_ATUAL = "(SELECT app.dojo_atual())"
_POLITICA_ANTES = f"dojo_id = {_DOJO_ATUAL}"
_POLITICA = (
    f"dojo_id = {_DOJO_ATUAL} OR (dojo_id IS NULL AND (SELECT app.usuario_atual()) IN (solicitante_id, titular_id))"
)

_SQL_DOJOS = """
CREATE FUNCTION app.dojos_do_titular() RETURNS SETOF uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
    SELECT d.id FROM app.dojo AS d
    WHERE d.tipo <> 'tecnico_legado' AND app.usuario_atual() IS NOT NULL AND (
        EXISTS (SELECT 1 FROM app.vinculo_dojo AS v WHERE v.dojo_id = d.id AND v.usuario_id = app.usuario_atual())
        OR EXISTS (
            SELECT 1 FROM app.sessao_analise AS s WHERE s.dojo_id = d.id AND s.criada_por = app.usuario_atual()
        )
        OR EXISTS (
            SELECT 1 FROM app.consentimento AS c WHERE c.dojo_id = d.id AND c.titular_id = app.usuario_atual()
        )
        OR EXISTS (
            SELECT 1 FROM app.compartilhamento AS c WHERE c.dojo_id = d.id AND c.titular_id = app.usuario_atual()
        )
        OR EXISTS (SELECT 1 FROM app.meta AS m WHERE m.dojo_id = d.id AND m.kendoca_id = app.usuario_atual())
        OR EXISTS (SELECT 1 FROM app.parecer AS p WHERE p.dojo_id = d.id AND p.kendoca_id = app.usuario_atual())
    )
    ORDER BY d.id
$$;
"""

_SQL_UNICO_GESTOR = """
CREATE FUNCTION app.unico_gestor(titular uuid) RETURNS boolean
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    IF titular IS DISTINCT FROM app.usuario_atual() AND NOT EXISTS (
        SELECT 1 FROM app.responsavel AS r
        WHERE r.menor_id = titular AND r.responsavel_id = app.usuario_atual()
        AND r.confirmado_em IS NOT NULL AND r.encerrado_em IS NULL
    ) THEN
        RAISE EXCEPTION 'unico_gestor: só o titular ou o responsável' USING ERRCODE = '42501';
    END IF;
    RETURN EXISTS (
        SELECT 1 FROM app.vinculo_dojo AS v
        WHERE v.usuario_id = titular AND v.papel = 'gestor' AND v.situacao = 'ativo'
        AND NOT EXISTS (
            SELECT 1 FROM app.vinculo_dojo AS o JOIN app.usuario AS u ON u.id = o.usuario_id
            WHERE o.dojo_id = v.dojo_id AND o.papel = 'gestor' AND o.situacao = 'ativo'
            AND o.usuario_id <> titular AND u.situacao <> 'exclusao_pendente'
        )
    );
END
$$;
"""

_SQL_CONFERIR = """
CREATE FUNCTION app.conferir_exclusao(titular uuid) RETURNS void
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    IF titular IS DISTINCT FROM app.usuario_atual()
    OR NOT EXISTS (SELECT 1 FROM app.usuario AS u WHERE u.id = titular AND u.situacao = 'exclusao_pendente')
    OR NOT EXISTS (
        SELECT 1 FROM app.tarefa AS t
        WHERE t.titular_id = titular AND t.tipo = 'exclusao' AND t.situacao = 'executando'
    ) THEN
        RAISE EXCEPTION 'exclusão sem pedido em execução' USING ERRCODE = '42501';
    END IF;
END
$$;
"""

# Sessões do titular: base de vídeos, keypoints, análises, eventos e avaliações.
_SESSOES = "SELECT s.id FROM app.sessao_analise AS s WHERE s.criada_por = titular"
_ANALISES = f"SELECT a.id FROM app.analise AS a WHERE a.sessao_id IN ({_SESSOES})"
_EVENTOS = f"SELECT e.id FROM app.evento AS e WHERE e.analise_id IN ({_ANALISES})"
_AVALIACOES = f"SELECT v.id FROM app.avaliacao AS v WHERE v.evento_id IN ({_EVENTOS})"
_VIDEOS = f"SELECT v.id FROM app.video AS v WHERE v.sessao_id IN ({_SESSOES})"

_SQL_ARQUIVOS = f"""
CREATE FUNCTION app.arquivos_do_titular(titular uuid) RETURNS SETOF text
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    PERFORM app.conferir_exclusao(titular);
    RETURN QUERY
    SELECT v.storage_ref FROM app.video AS v WHERE v.id IN ({_VIDEOS}) AND v.storage_ref IS NOT NULL
    UNION ALL
    SELECT 'tmp/' || replace(v.id::text, '-', '') FROM app.video AS v WHERE v.id IN ({_VIDEOS})
    UNION ALL
    SELECT p.storage_ref FROM app.pose_ref AS p WHERE p.sessao_id IN ({_SESSOES})
    UNION ALL
    SELECT x.storage_ref FROM app.exportacao AS x
    WHERE (x.titular_id = titular OR x.solicitante_id = titular) AND x.storage_ref IS NOT NULL;
END
$$;
"""

_SQL_EXCLUIR = f"""
CREATE FUNCTION app.excluir_titular(titular uuid, agora timestamptz) RETURNS void
LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    anonimo text := 'excluida-' || titular::text || '@excluida.invalid';
    endereco text;
BEGIN
    PERFORM app.conferir_exclusao(titular);
    SELECT u.email INTO endereco FROM app.usuario AS u WHERE u.id = titular FOR UPDATE;

    -- Conteúdo do titular, das folhas para a raiz.
    DELETE FROM app.revisao WHERE avaliacao_id IN ({_AVALIACOES});
    DELETE FROM app.avaliacao WHERE id IN ({_AVALIACOES});
    DELETE FROM app.evento WHERE id IN ({_EVENTOS});
    DELETE FROM app.parecer
    WHERE kendoca_id = titular OR sessao_id IN ({_SESSOES}) OR analise_id IN ({_ANALISES});
    DELETE FROM app.meta WHERE kendoca_id = titular;
    DELETE FROM app.exportacao WHERE titular_id = titular OR solicitante_id = titular;
    -- A tarefa de exclusão fica: é o registro do pedido (e a de um menor pedida por este responsável continua).
    DELETE FROM app.tarefa
    WHERE tipo <> 'exclusao' AND (solicitante_id = titular OR titular_id = titular OR analise_id IN ({_ANALISES}));
    DELETE FROM app.analise WHERE id IN ({_ANALISES});
    DELETE FROM app.features_ref WHERE video_id IN ({_VIDEOS});
    DELETE FROM app.pose_ref WHERE sessao_id IN ({_SESSOES});
    DELETE FROM app.video WHERE id IN ({_VIDEOS});
    DELETE FROM app.sessao_analise WHERE criada_por = titular;
    DELETE FROM app.compartilhamento WHERE titular_id = titular OR destinatario_id = titular;
    DELETE FROM app.consentimento WHERE titular_id = titular;

    -- Responsável: o pedido do menor some; o vínculo em que o titular é o responsável termina, sem o e-mail.
    DELETE FROM app.responsavel WHERE menor_id = titular;
    UPDATE app.responsavel
    SET encerrado_em = coalesce(encerrado_em, greatest(agora, criado_em)), token_sha256 = NULL, expira_em = NULL,
        email = anonimo
    WHERE responsavel_id = titular;

    DELETE FROM app.convite WHERE aceito_por = titular OR (aceito_por IS NULL AND email = endereco);
    DELETE FROM app.vinculo_dojo WHERE usuario_id = titular;

    -- Identidade.
    DELETE FROM app.codigo_recuperacao WHERE usuario_id = titular;
    DELETE FROM app.sessao_usuario WHERE usuario_id = titular;
    DELETE FROM app.token_uso_unico WHERE usuario_id = titular;
    DELETE FROM app.credencial WHERE usuario_id = titular;
    DELETE FROM app.administrador_plataforma WHERE usuario_id = titular;
    DELETE FROM app.limite_tentativa WHERE chave = 'conta:' || titular::text;

    UPDATE app.usuario
    SET email = anonimo, nome = 'Conta excluída', graduacao = NULL, data_nascimento = DATE '1900-01-01',
        situacao = 'excluida', email_confirmado_em = NULL, atualizado_em = agora
    WHERE id = titular;
END
$$;
"""

_FUNCOES = (
    ("app.dojos_do_titular()", _SQL_DOJOS),
    ("app.unico_gestor(uuid)", _SQL_UNICO_GESTOR),
    ("app.conferir_exclusao(uuid)", _SQL_CONFERIR),
    ("app.arquivos_do_titular(uuid)", _SQL_ARQUIVOS),
    ("app.excluir_titular(uuid, timestamptz)", _SQL_EXCLUIR),
)


def _trocar_check(tabela: str, nome: str, condicao: str) -> None:
    op.drop_constraint(op.f(f"ck_{tabela}_{nome}"), tabela, schema=APP, type_="check")
    op.create_check_constraint(op.f(f"ck_{tabela}_{nome}"), tabela, condicao, schema=APP)


def _trocar_politica(condicao: str) -> None:
    op.execute("DROP POLICY tarefa_dojo ON app.tarefa")
    op.execute(f"CREATE POLICY tarefa_dojo ON app.tarefa USING ({condicao}) WITH CHECK ({condicao})")


def upgrade() -> None:
    _trocar_check("usuario", "situacao", _SITUACOES)
    _trocar_check("token_uso_unico", "finalidade", _FINALIDADES)

    _trocar_check("tarefa", "tipo", _TIPOS)
    _trocar_check("tarefa", "resultado", _RESULTADO)
    op.alter_column("tarefa", "dojo_id", existing_type=sa.Uuid(), nullable=True, schema=APP)
    op.add_column("tarefa", sa.Column("titular_id", sa.Uuid(), nullable=True), schema=APP)
    op.create_foreign_key(
        op.f("fk_tarefa_titular_id"),
        "tarefa",
        "usuario",
        ["titular_id"],
        ["id"],
        source_schema=APP,
        referent_schema=APP,
    )
    op.create_index(op.f("ix_tarefa_titular_id"), "tarefa", ["titular_id"], unique=False, schema=APP)
    op.create_check_constraint(
        op.f("ck_tarefa_dojo"), "tarefa", "(tipo = 'analise') = (dojo_id IS NOT NULL)", schema=APP
    )
    op.create_check_constraint(
        op.f("ck_tarefa_titular"), "tarefa", "(tipo = 'analise') = (titular_id IS NULL)", schema=APP
    )
    _trocar_politica(_POLITICA)

    op.create_table(
        "exportacao",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("titular_id", sa.Uuid(), nullable=False),
        sa.Column("solicitante_id", sa.Uuid(), nullable=False),
        sa.Column("tarefa_id", sa.Uuid(), nullable=False),
        sa.Column("incluir_midia", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("storage_ref", sa.Text(), nullable=True),
        sa.Column("sha256", sa.Text(), nullable=True),
        sa.Column("tamanho_bytes", sa.BigInteger(), nullable=True),
        sa.Column("concluida_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expira_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("apagada_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("criada_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name=op.f("ck_exportacao_sha256_hex")),
        sa.CheckConstraint(
            "storage_ref IS NULL OR (sha256 IS NOT NULL AND tamanho_bytes >= 0 AND concluida_em IS NOT NULL "
            "AND expira_em > concluida_em)",
            name=op.f("ck_exportacao_arquivo_completo"),
        ),
        sa.CheckConstraint("apagada_em IS NULL OR storage_ref IS NULL", name=op.f("ck_exportacao_apagada_sem_arquivo")),
        sa.ForeignKeyConstraint(["titular_id"], ["app.usuario.id"], name=op.f("fk_exportacao_titular_id")),
        sa.ForeignKeyConstraint(["solicitante_id"], ["app.usuario.id"], name=op.f("fk_exportacao_solicitante_id")),
        sa.ForeignKeyConstraint(["tarefa_id"], ["app.tarefa.id"], name=op.f("fk_exportacao_tarefa_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_exportacao")),
        sa.UniqueConstraint("tarefa_id", name=op.f("uq_exportacao_tarefa_id")),
        schema=APP,
    )
    op.create_index(op.f("ix_exportacao_titular_id"), "exportacao", ["titular_id"], unique=False, schema=APP)
    op.execute(f"GRANT SELECT, INSERT, UPDATE ON app.exportacao TO {PAPEL_APP}")

    for assinatura, sql in _FUNCOES:
        op.execute(sql)
        op.execute(f"REVOKE ALL ON FUNCTION {assinatura} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {assinatura} TO {PAPEL_APP}")


def downgrade() -> None:
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM app.tarefa WHERE tipo <> 'analise') "
        "OR EXISTS (SELECT 1 FROM app.exportacao) "
        "OR EXISTS (SELECT 1 FROM app.usuario WHERE situacao IN ('exclusao_pendente', 'excluida')) "
        "OR EXISTS (SELECT 1 FROM app.token_uso_unico WHERE finalidade = 'cancelar_exclusao') THEN RAISE EXCEPTION "
        "'há exportações, exclusões ou contas excluídas: apague-as antes, com aprovação (F06-07c2, T8 e T10)'; "
        "END IF; END $$"
    )
    for assinatura, _ in reversed(_FUNCOES):
        op.execute(f"DROP FUNCTION {assinatura}")
    op.drop_index(op.f("ix_exportacao_titular_id"), table_name="exportacao", schema=APP)
    op.drop_table("exportacao", schema=APP)

    _trocar_politica(_POLITICA_ANTES)
    op.drop_constraint(op.f("ck_tarefa_titular"), "tarefa", schema=APP, type_="check")
    op.drop_constraint(op.f("ck_tarefa_dojo"), "tarefa", schema=APP, type_="check")
    op.drop_index(op.f("ix_tarefa_titular_id"), table_name="tarefa", schema=APP)
    op.drop_constraint(op.f("fk_tarefa_titular_id"), "tarefa", schema=APP, type_="foreignkey")
    op.drop_column("tarefa", "titular_id", schema=APP)
    op.alter_column("tarefa", "dojo_id", existing_type=sa.Uuid(), nullable=False, schema=APP)
    _trocar_check("tarefa", "resultado", _RESULTADO_ANTES)
    _trocar_check("tarefa", "tipo", _TIPOS_ANTES)

    _trocar_check("token_uso_unico", "finalidade", _FINALIDADES_ANTES)
    _trocar_check("usuario", "situacao", _SITUACOES_ANTES)
