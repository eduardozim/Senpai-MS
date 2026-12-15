"""Contrato OpenAPI versionado em `apps/backend/openapi.json` (decisão N6; F06-02, #106).

O arquivo é gerado a partir do código, sem banco. Um teste confere que ele bate com o código; assim o CI cobra o
contrato. A comparação ignora a diferença entre CRLF e LF, porque o Git no Windows troca o fim de linha.
"""

from __future__ import annotations

import json
from pathlib import Path

from senpai_backend.api.app import create_app
from senpai_backend.api.config import Configuracao

# src/senpai_backend/api/contrato.py -> apps/backend/openapi.json. Só vale num checkout (instalação editável);
# instalado sem -e, como no CI e na imagem, o caminho cai fora do repositório.
ARQUIVO = Path(__file__).resolve().parents[3] / "openapi.json"


def arquivo_padrao() -> Path | None:
    """O `openapi.json` do checkout, ou None se o pacote não está instalado a partir do repositório."""
    return ARQUIVO if (ARQUIVO.parent / "pyproject.toml").is_file() else None


def gerar() -> str:
    app = create_app(Configuracao(database_url=None))
    return json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n"


def confere(arquivo: Path) -> bool:
    return arquivo.is_file() and arquivo.read_text(encoding="utf-8").replace("\r\n", "\n") == gerar()


def gravar(arquivo: Path) -> None:
    arquivo.write_text(gerar(), encoding="utf-8", newline="\n")
