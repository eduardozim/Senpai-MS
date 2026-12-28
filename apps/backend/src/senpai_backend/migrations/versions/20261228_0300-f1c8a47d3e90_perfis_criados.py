"""Perfis de acesso criados pelo administrador, no vínculo e no convite (#281, etapa 4c; decisões PD1 a PD10).

- **`vinculo_dojo.perfil_id`** e **`convite.perfil_id`:** o perfil derivado; nulo quer dizer o original do papel, Sensei
  ou Gestor. A chave estrangeira leva o papel junto: um perfil de professor não entra num vínculo de gestor. Nenhuma
  linha existente muda.
- **`perfil_acesso` e `perfil_permissao`:** o administrador passa a criar, e a renomear os derivados.
- **`app.arquivar_perfil`** e o gatilho `perfil_ativo`: a exclusão trava o perfil e confere o uso em todos os dojos; quem
  tenta recebê-lo ao mesmo tempo espera e, depois, é recusado (PD4).
- **`app.uso_dos_perfis`:** quantas pessoas e convites pendentes cada perfil tem, só para o administrador.
- **`app.unico_gestor`:** só conta o Gestor original (PD8).
- **`app.auditoria_da_plataforma`:** o nome do perfil, quando o alvo é um perfil ou uma permissão.

O downgrade recusa enquanto houver perfil criado, mesmo excluído: sem ele, a pessoa ganharia o acesso todo do papel.

Revision ID: f1c8a47d3e90
Revises: d3a9f6b27c14
Create Date: 2026-12-28 03:00:00+00:00

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f1c8a47d3e90"
down_revision: str | Sequence[str] | None = "d3a9f6b27c14"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"
PAPEL_APP = "senpai_app"
_ADMIN = "EXISTS (SELECT 1 FROM app.administrador_plataforma AS a WHERE a.usuario_id = app.usuario_atual())"
_ORIGINAIS = "'00000000-0000-4000-8000-000000000011', '00000000-0000-4000-8000-000000000012'"

# O que falta (`{v}`, `{o}`, `{nome}`, `{perfil}`) muda entre esta revisão e a anterior.
_UNICO_GESTOR = """
CREATE OR REPLACE FUNCTION app.unico_gestor(titular uuid) RETURNS boolean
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
        WHERE v.usuario_id = titular AND v.papel = 'gestor' AND v.situacao = 'ativo'{v}
        AND NOT EXISTS (
            SELECT 1 FROM app.vinculo_dojo AS o JOIN app.usuario AS u ON u.id = o.usuario_id
            WHERE o.dojo_id = v.dojo_id AND o.papel = 'gestor' AND o.situacao = 'ativo'{o}
            AND o.usuario_id <> titular AND u.situacao <> 'exclusao_pendente'
        )
    );
END
$$;
"""

_AUDITORIA = """
CREATE OR REPLACE FUNCTION app.auditoria_da_plataforma(
    p_desde timestamptz, p_ate timestamptz, p_acao text, p_prefixos text[], p_dojo uuid, p_sem_dojo boolean,
    p_pessoa uuid, p_antes timestamptz, p_antes_id uuid, p_limite integer
)
RETURNS TABLE (
    id uuid, em timestamptz, acao text, ator_id uuid, ator_nome text, dojo_id uuid, dojo_nome text, alvo_tipo text,
    alvo_id uuid, alvo_nome text
)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM app.administrador_plataforma AS a WHERE a.usuario_id = app.usuario_atual()) THEN
        RAISE EXCEPTION 'auditoria_da_plataforma: só o administrador da plataforma' USING ERRCODE = '42501';
    END IF;
    RETURN QUERY
    SELECT r.id, r.em, r.acao, r.ator_id, ator.nome, r.dojo_id, d.nome, r.alvo_tipo, r.alvo_id, {nome}
    FROM app.auditoria AS r
    LEFT JOIN app.usuario AS ator ON ator.id = r.ator_id
    LEFT JOIN app.dojo AS d ON d.id = r.dojo_id
    LEFT JOIN app.usuario AS alvo ON r.alvo_tipo = 'usuario' AND alvo.id = r.alvo_id
{perfil}    WHERE (p_desde IS NULL OR r.em >= p_desde)
        AND (p_ate IS NULL OR r.em < p_ate)
        AND (p_acao IS NULL OR r.acao = p_acao)
        AND (p_prefixos IS NULL OR split_part(r.acao, '.', 1) = ANY (p_prefixos))
        AND (p_dojo IS NULL OR r.dojo_id = p_dojo)
        AND (NOT p_sem_dojo OR r.dojo_id IS NULL)
        AND (p_pessoa IS NULL OR r.ator_id = p_pessoa OR (r.alvo_tipo = 'usuario' AND r.alvo_id = p_pessoa))
        AND (p_antes IS NULL OR r.em < p_antes OR (r.em = p_antes AND p_antes_id IS NOT NULL AND r.id < p_antes_id))
    ORDER BY r.em DESC, r.id DESC
    LIMIT p_limite;
END
$$;
"""

_SQL_ATIVO = """
CREATE FUNCTION app.perfil_ativo() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    -- A trava espera uma exclusão em andamento e lê o perfil de novo depois dela.
    PERFORM 1 FROM app.perfil_acesso AS p WHERE p.id = NEW.perfil_id AND p.arquivado_em IS NULL FOR KEY SHARE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'perfil excluído ou inexistente' USING ERRCODE = '23503', CONSTRAINT = 'perfil_ativo';
    END IF;
    RETURN NEW;
END
$$;
"""

_SQL_USO = """
CREATE FUNCTION app.uso_dos_perfis(p_agora timestamptz)
RETURNS TABLE (perfil_id uuid, pessoas bigint, convites bigint)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM app.administrador_plataforma AS a WHERE a.usuario_id = app.usuario_atual()) THEN
        RAISE EXCEPTION 'uso_dos_perfis: só o administrador da plataforma' USING ERRCODE = '42501';
    END IF;
    RETURN QUERY
    SELECT p.id,
        (SELECT count(DISTINCT v.usuario_id) FROM app.vinculo_dojo AS v
         WHERE v.papel = p.papel_base AND v.situacao <> 'encerrado'
         AND v.perfil_id IS NOT DISTINCT FROM CASE WHEN p.sistema THEN NULL ELSE p.id END),
        (SELECT count(*) FROM app.convite AS c
         WHERE c.papel = p.papel_base AND c.aceito_em IS NULL AND c.revogado_em IS NULL AND c.expira_em > p_agora
         AND c.perfil_id IS NOT DISTINCT FROM CASE WHEN p.sistema THEN NULL ELSE p.id END)
    FROM app.perfil_acesso AS p WHERE p.arquivado_em IS NULL;
END
$$;
"""

_SQL_ARQUIVAR = """
CREATE FUNCTION app.arquivar_perfil(p_perfil uuid, p_agora timestamptz) RETURNS text
LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    original boolean;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM app.administrador_plataforma AS a WHERE a.usuario_id = app.usuario_atual()) THEN
        RAISE EXCEPTION 'arquivar_perfil: só o administrador da plataforma' USING ERRCODE = '42501';
    END IF;
    -- Espera quem está atribuindo o perfil; a contagem, depois da trava, já enxerga essas linhas.
    SELECT p.sistema INTO original FROM app.perfil_acesso AS p
    WHERE p.id = p_perfil AND p.arquivado_em IS NULL FOR UPDATE;
    IF NOT FOUND THEN
        RETURN 'nao-encontrado';
    END IF;
    IF original THEN
        RETURN 'perfil-original';
    END IF;
    IF EXISTS (SELECT 1 FROM app.vinculo_dojo AS v WHERE v.perfil_id = p_perfil AND v.situacao <> 'encerrado')
    OR EXISTS (
        SELECT 1 FROM app.convite AS c
        WHERE c.perfil_id = p_perfil AND c.aceito_em IS NULL AND c.revogado_em IS NULL AND c.expira_em > p_agora
    ) THEN
        RETURN 'perfil-em-uso';
    END IF;
    UPDATE app.perfil_acesso AS p SET arquivado_em = p_agora WHERE p.id = p_perfil;
    RETURN NULL;
END
$$;
"""
_FUNCOES = ("app.uso_dos_perfis(timestamptz)", "app.arquivar_perfil(uuid, timestamptz)")


def upgrade() -> None:
    op.create_unique_constraint("uq_perfil_acesso_id_papel_base", "perfil_acesso", ["id", "papel_base"], schema=APP)
    op.execute(_SQL_ATIVO)
    op.execute("REVOKE ALL ON FUNCTION app.perfil_ativo() FROM PUBLIC")
    for tabela in ("vinculo_dojo", "convite"):
        op.add_column(tabela, sa.Column("perfil_id", sa.Uuid(), nullable=True), schema=APP)
        op.create_foreign_key(
            f"fk_{tabela}_perfil_id",
            tabela,
            "perfil_acesso",
            ["perfil_id", "papel"],
            ["id", "papel_base"],
            source_schema=APP,
            referent_schema=APP,
        )
        op.create_check_constraint(
            op.f(f"ck_{tabela}_perfil_derivado"), tabela, f"perfil_id NOT IN ({_ORIGINAIS})", schema=APP
        )
        op.create_index(op.f(f"ix_{tabela}_perfil_id"), tabela, ["perfil_id"], unique=False, schema=APP)
        op.execute(
            f"CREATE TRIGGER perfil_ativo BEFORE INSERT OR UPDATE OF perfil_id ON app.{tabela} "
            "FOR EACH ROW WHEN (NEW.perfil_id IS NOT NULL) EXECUTE FUNCTION app.perfil_ativo()"
        )

    op.execute(
        f"CREATE POLICY perfil_acesso_criacao ON app.perfil_acesso FOR INSERT WITH CHECK ({_ADMIN} AND NOT sistema)"
    )
    op.execute(
        f"CREATE POLICY perfil_acesso_admin ON app.perfil_acesso FOR UPDATE USING ({_ADMIN} AND NOT sistema) "
        f"WITH CHECK ({_ADMIN} AND NOT sistema)"
    )
    op.execute(f"CREATE POLICY perfil_permissao_criacao ON app.perfil_permissao FOR INSERT WITH CHECK ({_ADMIN})")
    op.execute(f"GRANT INSERT (id, nome, papel_base, criado_em), UPDATE (nome) ON app.perfil_acesso TO {PAPEL_APP}")
    op.execute(f"GRANT INSERT (perfil_id, permissao, ligada) ON app.perfil_permissao TO {PAPEL_APP}")

    op.execute(_SQL_USO)
    op.execute(_SQL_ARQUIVAR)
    for funcao in _FUNCOES:
        op.execute(f"REVOKE ALL ON FUNCTION {funcao} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {funcao} TO {PAPEL_APP}")
    op.execute(_UNICO_GESTOR.format(v=" AND v.perfil_id IS NULL", o=" AND o.perfil_id IS NULL"))
    op.execute(
        _AUDITORIA.format(
            nome="COALESCE(alvo.nome, perfil.nome)",
            perfil="    LEFT JOIN app.perfil_acesso AS perfil ON perfil.id = r.alvo_id\n"
            "        AND (r.alvo_tipo = 'perfil_acesso' OR starts_with(r.alvo_tipo, 'permissao_'))\n",
        )
    )


def downgrade() -> None:
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM app.perfil_acesso WHERE NOT sistema) THEN RAISE EXCEPTION "
        "'há perfis criados pelo administrador: retire-os antes, com aprovação (#281, etapa 4c)'; "
        "END IF; END $$"
    )
    op.execute(_AUDITORIA.format(nome="alvo.nome", perfil=""))
    op.execute(_UNICO_GESTOR.format(v="", o=""))
    for funcao in _FUNCOES:
        op.execute(f"DROP FUNCTION {funcao}")
    op.execute(f"REVOKE INSERT (perfil_id, permissao, ligada) ON app.perfil_permissao FROM {PAPEL_APP}")
    op.execute(f"REVOKE INSERT (id, nome, papel_base, criado_em), UPDATE (nome) ON app.perfil_acesso FROM {PAPEL_APP}")
    op.execute("DROP POLICY perfil_permissao_criacao ON app.perfil_permissao")
    op.execute("DROP POLICY perfil_acesso_admin ON app.perfil_acesso")
    op.execute("DROP POLICY perfil_acesso_criacao ON app.perfil_acesso")
    for tabela in ("convite", "vinculo_dojo"):
        op.execute(f"DROP TRIGGER perfil_ativo ON app.{tabela}")
        op.drop_index(op.f(f"ix_{tabela}_perfil_id"), table_name=tabela, schema=APP)
        op.drop_constraint(op.f(f"ck_{tabela}_perfil_derivado"), tabela, schema=APP, type_="check")
        op.drop_constraint(f"fk_{tabela}_perfil_id", tabela, schema=APP, type_="foreignkey")
        op.drop_column(tabela, "perfil_id", schema=APP)
    op.execute("DROP FUNCTION app.perfil_ativo()")
    op.drop_constraint("uq_perfil_acesso_id_papel_base", "perfil_acesso", schema=APP, type_="unique")
