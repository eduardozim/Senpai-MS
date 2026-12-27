"""API: log de requisições sanitizado, cabeçalhos comuns e telemetria desligada (F06-02, #106)."""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from fastapi.testclient import TestClient
from websockets.exceptions import InvalidStatus
from websockets.sync.client import connect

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


# --- WebSockets e serviços locais (#266) -------------------------------------------------------------------------

UM_ID = "33333333-3333-4333-8333-333333333333"
RAIZ = Path(__file__).resolve().parents[3]


def test_websocket_recusado_pelo_uvicorn_de_verdade(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    """O uvicorn escreveria `IP - "WebSocket /caminho?query"`; só a nossa linha pode sair."""
    config = uvicorn.Config(
        create_app(Configuracao(database_url=None)), host="127.0.0.1", port=0, access_log=False, log_config=None
    )
    servidor = uvicorn.Server(config)
    fio = threading.Thread(target=servidor.run, daemon=True)
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        fio.start()
        for _ in range(500):
            if servidor.started:
                break
            time.sleep(0.01)
        porta = servidor.servers[0].sockets[0].getsockname()[1]
        capsys.readouterr()
        url = f"ws://127.0.0.1:{porta}/api/v1/ws/transmissoes/{UM_ID}?dojo_id={UM_ID}&token={SEGREDO}"
        with pytest.raises(InvalidStatus):
            connect(url)
        servidor.should_exit = True
        fio.join(10)
    assert not fio.is_alive()
    # O log geral do uvicorn continua (partida e fim), sem a linha do WebSocket.
    geral = [r.getMessage() for r in caplog.records if r.name == "uvicorn.error"]
    assert any("startup complete" in linha for linha in geral)
    assert not any("WebSocket" in linha for linha in geral)
    [linha] = _linhas(capsys)
    assert linha == {
        "evento": "websocket",
        "rota": "/api/v1/ws/transmissoes/{transmissao_id}",
        "resultado": "recusado",
        "codigo": 4403,  # sem `Origin`
    }


def test_filtro_do_uvicorn_entra_uma_vez() -> None:
    logs.configurar()
    logs.configurar()
    filtros = logging.getLogger("uvicorn.error").filters
    assert sum(type(f).__name__ == "_SemWebSocketDoUvicorn" for f in filtros) == 1


@pytest.mark.parametrize("servidor", ["web/sistema.conf", "web/site.conf", "celular/celular.conf"])
def test_nginx_sem_log_de_acesso(servidor: str) -> None:
    conf = (RAIZ / "infrastructure" / "docker" / servidor).read_text(encoding="utf-8")
    assert re.findall(r"^\s*(access_log [^;]+);", conf, re.MULTILINE) == ["access_log off"]
    assert re.findall(r"^\s*(error_log [^;]+);", conf, re.MULTILINE) == ["error_log /dev/stderr crit"]


def test_gateway_so_avisos_e_erros() -> None:
    pasta = RAIZ / "infrastructure" / "docker"
    assert re.search(r"^logLevel: warn$", (pasta / "gateway/mediamtx.yml").read_text(encoding="utf-8"), re.MULTILINE)
    assert "MTX_LOGLEVEL: ${SENPAI_GATEWAY_LOG:-warn}" in (pasta / "compose.yaml").read_text(encoding="utf-8")
