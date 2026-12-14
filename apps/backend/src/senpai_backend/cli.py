"""Linha de comando do backend.

- `python -m senpai_backend verificar`: confere a configuração e a conexão com o banco.
- `python -m senpai_backend importar-legado --origem <pasta> --relatorio <pasta> [--dry-run]`: importa o JSON do
  legado (F05-04, #94).

Mostra a URL sem a senha e, em caso de falha, só o tipo do erro ou uma mensagem sem valores.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from senpai_backend.db import DatabaseConfigError, create_db_engine, database_url, safe_url, server_version
from senpai_backend.legado import fontes, importador, origem, relatorio


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m senpai_backend")
    sub = parser.add_subparsers(dest="comando", required=True)
    sub.add_parser("verificar", help="confere a configuração e a conexão com o PostgreSQL")
    imp = sub.add_parser("importar-legado", help="importa o JSON do legado para o schema legado")
    imp.add_argument("--origem", type=Path, required=True, help="pasta do legado, como legacy/streamlit")
    imp.add_argument("--relatorio", type=Path, required=True, help="pasta do relatório, fora do repositório")
    imp.add_argument("--dry-run", action="store_true", help="importa e desfaz tudo no fim")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)

    try:
        url = database_url()
    except DatabaseConfigError as exc:
        print(f"erro de configuração: {exc}", file=sys.stderr)
        return 2

    if args.comando == "importar-legado":
        return _importar(args.origem, args.relatorio, args.dry_run)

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


def _importar(caminho: Path, pasta_relatorio: Path, dry_run: bool) -> int:
    try:
        fonte = origem.conferir(caminho, pasta_relatorio)
        lidos = fontes.ler(fonte.caminho)
    except (origem.OrigemError, fontes.FonteError) as exc:
        print(f"origem recusada: {exc}", file=sys.stderr)
        return 2

    engine = create_db_engine()
    try:
        resultado = importador.importar(engine, lidos, fonte.commit, dry_run)
    except importador.ImportacaoError as exc:
        print(f"importação desfeita: {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError as exc:
        print(f"importação desfeita: erro do banco ({type(exc).__name__})", file=sys.stderr)
        return 1
    finally:
        engine.dispose()

    json_path, md_path = relatorio.escrever(resultado, pasta_relatorio)
    estado = "gravado" if resultado.modo == "real" else "desfeito no fim (dry-run)"
    print(
        f"lote {resultado.lote_id} ({estado}): {resultado.total('lidos')} lidos, "
        f"{resultado.total('importados')} importados, {resultado.total('repetidos')} repetidos, "
        f"{resultado.total('rejeitados')} rejeitados"
    )
    print(f"relatório: {md_path} e {json_path.name}")
    return 0
