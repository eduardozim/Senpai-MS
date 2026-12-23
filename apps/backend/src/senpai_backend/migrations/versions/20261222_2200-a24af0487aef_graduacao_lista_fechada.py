"""Graduação em lista fechada (#173; ADR 0014).

- **Valores:** `sem` (sem graduação), `kyu6` a `kyu1` e `dan1` a `dan10`. Nulo quer dizer "não informada".
  `ck_usuario_graduacao` recusa qualquer outro valor.
- **Conversão:** antes da restrição, os textos livres reconhecíveis viram código, sem diferenciar maiúsculas:
  "3º Dan", "3 dan" e "3o dan" viram `dan3`; "1º Kyu", `kyu1`; "sem graduação", `sem`. O resto fica nulo. O log
  da migração mostra só os totais, nunca um valor.
- **Downgrade:** tira a restrição e devolve cada código como o nome em português ("3º Dan", "Sem graduação"). O
  texto que não foi reconhecido no upgrade não volta.
- `revisao.graduacao_revisor` não muda: é a graduação da época, em texto (ADR 0003).

Revision ID: a24af0487aef
Revises: 8c2e5a1f9d34
Create Date: 2026-12-22 22:00:00+00:00

"""

from __future__ import annotations

import logging
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a24af0487aef"
down_revision: str | Sequence[str] | None = "8c2e5a1f9d34"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Cópia fixa da lista desta revisão: a migração não importa os modelos, que podem mudar depois.
GRADUACOES = ("sem", *(f"kyu{n}" for n in range(6, 0, -1)), *(f"dan{n}" for n in range(1, 11)))
_LISTA = ", ".join(f"'{g}'" for g in GRADUACOES)

_CONVERTER = rf"""
WITH texto AS (
    SELECT id, regexp_replace(lower(btrim(graduacao)), '\s+', ' ', 'g') AS g
    FROM app.usuario
    WHERE graduacao IS NOT NULL
), lido AS (
    SELECT
        id,
        g,
        (regexp_match(g, '^([0-9]{{1,2}}) ?(º|°|o|ª)? ?dan$'))[1]::integer AS dan,
        (regexp_match(g, '^([0-9]{{1,2}}) ?(º|°|o|ª)? ?kyu$'))[1]::integer AS kyu
    FROM texto
)
UPDATE app.usuario AS u
SET graduacao = CASE
    WHEN lido.g IN ({_LISTA}) THEN lido.g
    WHEN lido.g IN ('sem graduação', 'sem graduacao', 'nenhuma') THEN 'sem'
    WHEN lido.dan BETWEEN 1 AND 10 THEN 'dan' || lido.dan
    WHEN lido.kyu BETWEEN 1 AND 6 THEN 'kyu' || lido.kyu
END
FROM lido
WHERE u.id = lido.id
"""

_DEVOLVER = r"""
UPDATE app.usuario
SET graduacao = CASE
    WHEN graduacao = 'sem' THEN 'Sem graduação'
    WHEN graduacao LIKE 'kyu%' THEN substr(graduacao, 4) || 'º Kyu'
    WHEN graduacao LIKE 'dan%' THEN substr(graduacao, 4) || 'º Dan'
END
WHERE graduacao IS NOT NULL
"""

_CONTAR = "SELECT count(*) FROM app.usuario WHERE graduacao IS NOT NULL"


def upgrade() -> None:
    if op.get_context().as_sql:  # SQL gerado sem banco (--sql): sem contagem
        op.execute(_CONVERTER)
    else:
        conexao = op.get_bind()
        antes = conexao.execute(sa.text(_CONTAR)).scalar_one()
        op.execute(_CONVERTER)
        depois = conexao.execute(sa.text(_CONTAR)).scalar_one()
        logging.getLogger("alembic.runtime.migration").info(
            "graduação: %d convertidas, %d sem correspondência ficaram como não informada", depois, antes - depois
        )
    op.execute(f"ALTER TABLE app.usuario ADD CONSTRAINT ck_usuario_graduacao CHECK (graduacao IN ({_LISTA}))")


def downgrade() -> None:
    op.execute("ALTER TABLE app.usuario DROP CONSTRAINT ck_usuario_graduacao")
    op.execute(_DEVOLVER)
