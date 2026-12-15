"""Contrato OpenAPI versionado (decisão N6; F06-02, #106). Se este teste falhar, rode
`python -m senpai_backend openapi` e revise o diff de `apps/backend/openapi.json`."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from senpai_backend import cli
from senpai_backend.api import contrato
from senpai_backend.api.app import create_app
from senpai_backend.api.config import Configuracao

BACKEND_DIR = Path(__file__).resolve().parents[1]


def test_contrato_versionado_bate_com_o_codigo() -> None:
    # Pelo caminho do repositório: no CI o pacote é instalado sem -e.
    arquivo = BACKEND_DIR / "openapi.json"
    assert contrato.confere(arquivo), "openapi.json desatualizado: rode python -m senpai_backend openapi"


def test_arquivo_padrao(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    monkeypatch.setattr(contrato, "ARQUIVO", tmp_path / "openapi.json")
    assert contrato.arquivo_padrao() == tmp_path / "openapi.json"
    assert cli.main(["openapi"]) == 0
    assert cli.main(["openapi", "--conferir"]) == 0

    (tmp_path / "pyproject.toml").unlink()
    assert contrato.arquivo_padrao() is None
    assert cli.main(["openapi", "--conferir"]) == 2
    assert "--arquivo" in capsys.readouterr().err


def test_contrato_so_tem_rotas_da_v1() -> None:
    documento = json.loads(contrato.gerar())
    assert all(caminho.startswith("/api/v1/") for caminho in documento["paths"])
    assert {"/api/v1/health", "/api/v1/ready", "/api/v1/auth/login", "/api/v1/me"} <= set(documento["paths"])
    ready = documento["paths"]["/api/v1/ready"]["get"]["responses"]["503"]
    assert ready["content"]["application/problem+json"]["schema"] == {"$ref": "#/components/schemas/Problema"}
    problema = documento["components"]["schemas"]["Problema"]
    assert {"type", "title", "status", "codigo"} <= set(problema["required"])


def test_esquema_fica_em_cache() -> None:
    app = create_app(Configuracao(database_url=None))
    assert app.openapi() is app.openapi()


def test_cli_grava_e_confere(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    arquivo = tmp_path / "openapi.json"
    assert cli.main(["openapi", "--conferir", "--arquivo", str(arquivo)]) == 1
    assert cli.main(["openapi", "--arquivo", str(arquivo)]) == 0
    assert cli.main(["openapi", "--conferir", "--arquivo", str(arquivo)]) == 0

    # O Git no Windows entrega o arquivo com CRLF; continua conferindo.
    arquivo.write_bytes(arquivo.read_bytes().replace(b"\n", b"\r\n"))
    assert cli.main(["openapi", "--conferir", "--arquivo", str(arquivo)]) == 0

    arquivo.write_text(arquivo.read_text(encoding="utf-8").replace("SenpAI API", "Outra"), encoding="utf-8")
    assert cli.main(["openapi", "--conferir", "--arquivo", str(arquivo)]) == 1
    assert "diverge" in capsys.readouterr().err


def test_cli_openapi_nao_precisa_de_banco(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SENPAI_DATABASE_URL", raising=False)
    assert cli.main(["openapi", "--arquivo", str(tmp_path / "x.json")]) == 0
