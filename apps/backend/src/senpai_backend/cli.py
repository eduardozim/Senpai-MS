"""Linha de comando do backend: `python -m senpai_backend verificar`.

Confere a configuração e a conexão com o banco. Mostra a URL sem a senha e, em caso de falha, só o tipo do erro.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from sqlalchemy.exc import SQLAlchemyError

from senpai_backend.db import DatabaseConfigError, create_db_engine, database_url, safe_url, server_version


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m senpai_backend")
    sub = parser.add_subparsers(dest="comando", required=True)
    sub.add_parser("verificar", help="confere a configuração e a conexão com o PostgreSQL")
    parser.parse_args(argv)

    try:
        url = database_url()
    except DatabaseConfigError as exc:
        print(f"erro de configuração: {exc}", file=sys.stderr)
        return 2

    engine = create_db_engine(url)
    try:
        version = server_version(engine)
    except SQLAlchemyError as exc:
        # Só o tipo: a mensagem do driver pode repetir host e usuário.
        print(f"falha na conexão com {safe_url(url)}: {type(exc).__name__}", file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    print(f"conectado a {safe_url(url)}: PostgreSQL {version}")
    return 0
