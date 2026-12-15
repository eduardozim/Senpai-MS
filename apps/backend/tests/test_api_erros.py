"""API: erros no formato RFC 9457, sem valores enviados (F06-02, #106)."""

from __future__ import annotations

import json
from collections.abc import Iterator

import httpx
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient

from senpai_backend.api.app import create_app
from senpai_backend.api.config import Configuracao
from senpai_backend.api.erros import MEDIA_TYPE, ProblemaHTTP

SEGREDO = "valor-que-nao-pode-voltar"


def _app() -> FastAPI:
    """A API real com rotas de teste que provocam cada tipo de erro."""
    app = create_app(Configuracao(database_url=None))

    @app.get("/api/v1/teste/numero/{n}")
    def numero(n: int) -> dict[str, int]:
        return {"n": n}

    @app.get("/api/v1/teste/falha")
    def falha() -> None:
        raise RuntimeError(SEGREDO)

    @app.get("/api/v1/teste/bule")
    def bule() -> None:
        raise HTTPException(status_code=418, detail=SEGREDO)

    @app.get("/api/v1/teste/problema")
    def problema() -> None:
        raise ProblemaHTTP(503, "banco-indisponivel")

    @app.get("/api/v1/teste/fluxo")
    def fluxo() -> StreamingResponse:
        def partes() -> Iterator[bytes]:
            yield b"inicio"
            raise RuntimeError(SEGREDO)

        return StreamingResponse(partes())

    return app


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(_app()) as c:
        yield c


def _logs(capsys: pytest.CaptureFixture[str]) -> list[dict[str, object]]:
    return [json.loads(linha) for linha in capsys.readouterr().out.splitlines() if linha.startswith("{")]


def _confere_problema(resposta: httpx.Response, status: int, codigo: str) -> dict[str, object]:
    assert resposta.status_code == status
    assert resposta.headers["content-type"] == MEDIA_TYPE
    assert resposta.headers["cache-control"] == "no-store"
    corpo = resposta.json()
    assert isinstance(corpo, dict)
    assert corpo["type"] == f"urn:senpai:erro:{codigo}"
    assert corpo["status"] == status
    assert corpo["codigo"] == codigo
    assert corpo["title"]
    assert corpo["request_id"] == resposta.headers["x-request-id"]
    assert SEGREDO not in resposta.text
    return corpo


def test_404_nao_repete_o_caminho(client: TestClient) -> None:
    resposta = client.get(f"/api/v1/{SEGREDO}")
    corpo = _confere_problema(resposta, 404, "nao-encontrado")
    assert "detail" not in corpo


def test_405_informa_os_metodos(client: TestClient) -> None:
    resposta = client.delete("/api/v1/health")
    _confere_problema(resposta, 405, "metodo-nao-permitido")
    assert resposta.headers["allow"] == "GET"


def test_422_sem_o_valor_enviado(client: TestClient) -> None:
    resposta = client.get(f"/api/v1/teste/numero/{SEGREDO}")
    corpo = _confere_problema(resposta, 422, "entrada-invalida")
    assert corpo["erros"] == [{"local": ["path", "n"], "tipo": "int_parsing"}]


def test_outro_status_http(client: TestClient) -> None:
    corpo = _confere_problema(client.get("/api/v1/teste/bule"), 418, "erro-http")
    assert "detail" not in corpo


def test_problema_da_rota(client: TestClient) -> None:
    _confere_problema(client.get("/api/v1/teste/problema"), 503, "banco-indisponivel")


def test_500_generico(client: TestClient, capsys: pytest.CaptureFixture[str]) -> None:
    capsys.readouterr()
    _confere_problema(client.get("/api/v1/teste/falha"), 500, "erro-interno")
    [linha] = _logs(capsys)
    assert linha["status"] == 500
    assert linha["erro"] == "RuntimeError"
    assert linha["rota"] == "/api/v1/teste/falha"
    assert SEGREDO not in json.dumps(linha)


def test_falha_depois_de_comecar_a_resposta(client: TestClient, capsys: pytest.CaptureFixture[str]) -> None:
    """Com a resposta já enviada não há como trocá-la; a exceção segue e o log registra 500."""
    capsys.readouterr()
    with pytest.raises(RuntimeError):
        client.get("/api/v1/teste/fluxo")
    [linha] = _logs(capsys)
    assert (linha["status"], linha["erro"]) == (500, "RuntimeError")
    assert SEGREDO not in json.dumps(linha)
