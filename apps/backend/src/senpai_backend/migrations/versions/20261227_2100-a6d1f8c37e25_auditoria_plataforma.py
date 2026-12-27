"""Auditoria da plataforma (#281, etapa 3; decisões AU1 a AU9).

- **`app.auditoria_da_plataforma(...)`** (SECURITY DEFINER): a política `auditoria_leitura` só mostra as linhas do dojo
  declarado, e as linhas sem dojo não aparecem para ninguém. A função lê todas, só para o administrador da plataforma
  (`app.usuario_atual()`), com o nome de quem fez, o do dojo e o do alvo, quando o alvo é uma conta. Sem e-mail.
- **`ix_auditoria_em`:** a lista vai da mais nova para a mais antiga.

Não altera linhas, políticas nem permissões da `auditoria`, que continua sem `UPDATE`, `DELETE` e `TRUNCATE`. O
downgrade só remove a função e o índice.

Revision ID: a6d1f8c37e25
Revises: e3b7c5a90d42
Create Date: 2026-12-27 21:00:00+00:00

"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "a6d1f8c37e25"
down_revision: str | Sequence[str] | None = "e3b7c5a90d42"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP = "app"
PAPEL_APP = "senpai_app"

_ASSINATURA = (
    "app.auditoria_da_plataforma(timestamptz, timestamptz, text, text[], uuid, boolean, uuid, timestamptz, uuid, "
    "integer)"
)
_SQL_AUDITORIA = """
CREATE FUNCTION app.auditoria_da_plataforma(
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
    SELECT r.id, r.em, r.acao, r.ator_id, ator.nome, r.dojo_id, d.nome, r.alvo_tipo, r.alvo_id, alvo.nome
    FROM app.auditoria AS r
    LEFT JOIN app.usuario AS ator ON ator.id = r.ator_id
    LEFT JOIN app.dojo AS d ON d.id = r.dojo_id
    LEFT JOIN app.usuario AS alvo ON r.alvo_tipo = 'usuario' AND alvo.id = r.alvo_id
    WHERE (p_desde IS NULL OR r.em >= p_desde)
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


def upgrade() -> None:
    op.create_index("ix_auditoria_em", "auditoria", ["em", "id"], unique=False, schema=APP)
    op.execute(_SQL_AUDITORIA)
    op.execute(f"REVOKE ALL ON FUNCTION {_ASSINATURA} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {_ASSINATURA} TO {PAPEL_APP}")


def downgrade() -> None:
    op.execute(f"DROP FUNCTION {_ASSINATURA}")
    op.drop_index("ix_auditoria_em", table_name="auditoria", schema=APP)
