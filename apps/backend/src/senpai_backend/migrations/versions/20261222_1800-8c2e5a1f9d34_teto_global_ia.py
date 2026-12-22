"""Teto global diário da IA da preparação física (SenpAI Mobile A4b, Senpai_Mobile_Android#4; ADR 0013).

- **`app.contar_tarefas_ia(desde)`:** quantas tarefas de IA (`ia-ficha` e `ia-leitura`) foram criadas desde o instante
  dado, de todas as pessoas. É `SECURITY DEFINER`, como `app.reservar_tarefa`: com o RLS, a API só vê as tarefas de
  quem pediu, e o teto (`SENPAI_LLM_LIMITE_GLOBAL_DIA`) vale para o servidor inteiro. Devolve só o número: nenhum ID,
  pedido ou resultado sai da função. Só o `senpai_app` executa.

Até a A5 (limites por pessoa), o teto protege o custo do provedor real. O downgrade só apaga a função.

Revision ID: 8c2e5a1f9d34
Revises: 6b1f3e8a2c47
Create Date: 2026-12-22 18:00:00+00:00

"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "8c2e5a1f9d34"
down_revision: str | Sequence[str] | None = "6b1f3e8a2c47"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PAPEL_APP = "senpai_app"

_CONTAR = """
CREATE FUNCTION app.contar_tarefas_ia(desde timestamptz)
RETURNS integer
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
    SELECT count(*)::integer FROM app.tarefa AS t
    WHERE t.tipo IN ('ia-ficha', 'ia-leitura') AND t.criada_em >= desde;
$$
"""


def upgrade() -> None:
    op.execute(_CONTAR)
    op.execute("REVOKE ALL ON FUNCTION app.contar_tarefas_ia(timestamptz) FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION app.contar_tarefas_ia(timestamptz) TO {PAPEL_APP}")


def downgrade() -> None:
    op.execute("DROP FUNCTION app.contar_tarefas_ia(timestamptz)")
