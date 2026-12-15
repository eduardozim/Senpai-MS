"""Configuração da API, lida das variáveis de ambiente (F06-02, #106; ADR 0007).

- **Banco:** `SENPAI_DATABASE_URL`, validada por `senpai_backend.db`. Sem ela a API sobe e o `/ready` responde 503;
  com uma URL inválida a API não sobe. Nesta etapa o banco só serve ao `/ready` (decisão O4).
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

from sqlalchemy.engine import URL

from senpai_backend.db import DATABASE_URL_ENV, database_url

PREFIXO = "/api/v1"


@dataclass(frozen=True)
class Configuracao:
    database_url: URL | None


def carregar(env: Mapping[str, str] | None = None) -> Configuracao:
    """Lê a configuração. Sem `env`, usa as variáveis do processo. URL inválida gera `DatabaseConfigError`."""
    source = os.environ if env is None else env
    if not source.get(DATABASE_URL_ENV, "").strip():
        return Configuracao(database_url=None)
    return Configuracao(database_url=database_url(source))
