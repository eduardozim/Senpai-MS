"""API: log de requisições sanitizado, cabeçalhos comuns e telemetria desligada (F06-02, #106)."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from senpai_backend.api import logs
from senpai_backend.api.app import create_app
from senpai_backend.api.config import Configuracao

SEGREDO = "valor-que-nao-pode-ir-ao-log"


def _linhas(capsys: pytest.CaptureFixture[str]) -> list[dict[str, object]]:
    return [json.loads(linha) for linha in capsys.readouterr().out.splitlines() if linha.startswith("{")]


def test_uma_linha_por_requisicao_sem_dados(capsys: pytest.CaptureFixture[str]) -> None:
    with TestClient(create_app(Configuracao(database_url=None))) as client:
        client.cookies.set("sessao", SEGREDO)
        capsys.readouterr()
        resposta = client.get(
            f"/api/v1/health?token={SEGREDO}",
            headers={"Authorization": f"Bearer {SEGREDO}", "X-Request-ID": SEGREDO},
        )
    [linha] = _linhas(capsys)
    assert set(linha) == {"evento", "request_id", "metodo", "rota", "status", "duracao_ms"}
    assert linha["evento"] == "requisicao"
    assert linha["metodo"] == "GET"
    assert linha["rota"] == "/api/v1/health"
    assert linha["status"] == 200
    assert isinstance(linha["duracao_ms"], float)
    # O ID é sempre gerado pela API; o enviado pelo cliente é ignorado.
    assert linha["request_id"] == resposta.headers["x-request-id"]
    assert len(resposta.headers["x-request-id"]) == 32
    assert SEGREDO not in json.dumps(linha)


def test_rota_desconhecida_nao_registra_o_caminho(capsys: pytest.CaptureFixture[str]) -> None:
    with TestClient(create_app(Configuracao(database_url=None))) as client:
        capsys.readouterr()
        client.get(f"/api/v1/alunos/{SEGREDO}")
    [linha] = _linhas(capsys)
    assert linha["rota"] is None
    assert linha["status"] == 404
    assert SEGREDO not in json.dumps(linha)


def test_cabecalhos_comuns() -> None:
    with TestClient(create_app(Configuracao(database_url=None))) as client:
        ok = client.get("/api/v1/health")
        erro = client.get("/api/v1/ready")
    assert ok.headers["x-content-type-options"] == "nosniff"
    # Desde a F06-03 toda resposta leva no-store: as de identidade têm segredos.
    assert ok.headers["cache-control"] == "no-store"
    assert erro.headers["x-content-type-options"] == "nosniff"
    assert erro.headers["cache-control"] == "no-store"
    assert ok.headers["x-request-id"] != erro.headers["x-request-id"]


def test_configurar_nao_duplica_a_saida() -> None:
    logs.configurar()
    logs.configurar()
    saidas = [h for h in logs.logger.handlers if isinstance(h, logs._SaidaPadrao)]
    assert len(saidas) == 1
    assert logs.logger.propagate is False


def test_telemetria_desligada(monkeypatch: pytest.MonkeyPatch) -> None:
    """Nem a variável de autoconfiguração do OpenTelemetry liga a telemetria do FastAPI."""
    monkeypatch.setenv("FASTAPI_OTEL_AUTO_CONFIGURE", "true")
    app = create_app(Configuracao(database_url=None))
    config = app._telemetry
    assert not any(config[chave] for chave in ("tracing", "metrics", "logs", "operation_spans", "auto_configure"))
    assert app._native_telemetry.enabled() is False
