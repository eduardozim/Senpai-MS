"""Aplica as migrações pendentes do banco local (#177), chamado por `tools/dev/ligar.sh`.

Uso: python -I tools/dev/migrar.py <caminho do .env> <caminho do alembic.ini>

A URL do dono do banco é montada só dentro deste processo, a partir da `SENPAI_DB_PASSWORD` e da `SENPAI_DB_PORT`
do `.env`. Ela não é impressa nem gravada em arquivo. Em caso de falha, só o tipo do erro aparece, porque a mensagem
de alguns erros do driver repete a URL.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from urllib.parse import quote


def ler_env(caminho: Path) -> dict[str, str]:
    """Lê as linhas `CHAVE=valor` do `.env`, sem interpretar nada além disso."""
    valores: dict[str, str] = {}
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, _, valor = linha.partition("=")
        valores[chave.strip()] = valor.strip().strip('"').strip("'")
    return valores


def main() -> int:
    if len(sys.argv) != 3:
        print("uso: migrar.py <.env> <alembic.ini>", file=sys.stderr)
        return 2
    valores = ler_env(Path(sys.argv[1]))
    senha = valores.get("SENPAI_DB_PASSWORD", "")
    if not senha:
        print(
            "migrar: a SENPAI_DB_PASSWORD está vazia no .env (manual, seção 4.4).",
            file=sys.stderr,
        )
        return 2
    porta = valores.get("SENPAI_DB_PORT") or "5432"
    os.environ["SENPAI_DATABASE_URL"] = (
        f"postgresql+psycopg://senpai:{quote(senha, safe='')}@127.0.0.1:{porta}/senpai_db"
    )
    from alembic.config import main as alembic

    try:
        alembic(argv=["-c", sys.argv[2], "upgrade", "head"])
    except SystemExit as saida:
        return int(saida.code or 0)
    except Exception as erro:  # noqa: BLE001 - só o tipo, nunca a mensagem (pode repetir a URL)
        print(
            f"migrar: as migrações falharam ({type(erro).__name__}).", file=sys.stderr
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
