"""Laboratório de IA: corrigir e apagar uma fonte (#299; decisões CA1 a CA5).

- **Permissões do `senpai_app`:** alterar o nome e o endereço de `lab_fonte`, e apagar linhas de `lab_fonte` e de
  `lab_licenca`. O RLS continua só com o administrador da plataforma.
- **Trava:** a chave estrangeira de `lab_video` recusa apagar a fonte ou a licença que já teve vídeo, mesmo retirado.

O downgrade só tira as permissões: nenhum dado muda.

Revision ID: b2f6d8a41e73
Revises: a7d4e1c95b36
Create Date: 2026-12-28 21:00:00+00:00

"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "b2f6d8a41e73"
down_revision: str | Sequence[str] | None = "a7d4e1c95b36"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PAPEL_APP = "senpai_app"


def upgrade() -> None:
    op.execute(f"GRANT UPDATE (nome, endereco) ON app.lab_fonte TO {PAPEL_APP}")
    op.execute(f"GRANT DELETE ON app.lab_fonte, app.lab_licenca TO {PAPEL_APP}")


def downgrade() -> None:
    op.execute(f"REVOKE DELETE ON app.lab_fonte, app.lab_licenca FROM {PAPEL_APP}")
    op.execute(f"REVOKE UPDATE (nome, endereco) ON app.lab_fonte FROM {PAPEL_APP}")
