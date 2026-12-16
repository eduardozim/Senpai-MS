"""Progresso das tarefas por WebSocket, `/api/v1/ws` (F06-06, #114; decisão S6), contra o PostgreSQL.

O cenário é o de `test_api_analises`: o kendoca de A pede a análise, assina a tarefa e recebe o andamento até o fim.
O intervalo de consulta cai para 50 ms no teste.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import pytest
import test_api_analises
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from test_api_analises import _tarefa, _trabalhador
from test_api_dojos import V1, Pessoa
from test_api_midia import Midia, _acoes

from senpai_backend.api.admissao import ServidorOcupado
from senpai_backend.api.rotas import ws

pytestmark = pytest.mark.postgres

# As fixtures do cenário de `test_api_analises`.
mundo = test_api_analises.mundo
cen = test_api_analises.cen

WS = f"wss://testserver{V1}/ws"  # o cookie de sessão é `Secure`: com `ws://` ele não vai


def _assinar(dojo: str, tarefa: str) -> dict[str, Any]:
    return {"assinar": {"dojo_id": dojo, "tarefa_id": tarefa}}


def _fechado(cliente: TestClient) -> int:
    with pytest.raises(WebSocketDisconnect) as fim, cliente.websocket_connect(WS):
        pass  # pragma: no cover - a conexão fecha antes de aceitar
    return fim.value.code


def test_entrada_recusada(cen: Midia, monkeypatch: pytest.MonkeyPatch) -> None:
    k, app = cen.a.kendoca, cen.mundo.app
    sem_origem = TestClient(app, base_url="https://testserver", cookies=k.client.cookies)
    assert _fechado(sem_origem) == ws.RECUSADO
    outra = TestClient(
        app, base_url="https://testserver", cookies=k.client.cookies, headers={"Origin": "https://x.test"}
    )
    assert _fechado(outra) == ws.RECUSADO
    assert _fechado(cen.mundo.cliente()) == ws.NAO_AUTENTICADO  # sem cookie de sessão
    monkeypatch.setattr(app.state, "sessoes", None)
    assert _fechado(k.client) == ws.INDISPONIVEL


def _ate_encerrar(conexao: Any) -> list[str]:
    situacoes: list[str] = []
    for _ in range(50):
        mensagem = conexao.receive_json()
        assert mensagem["tipo"] == "tarefa"
        situacoes.append(mensagem["tarefa"]["situacao"])
        if situacoes[-1] in ("concluida", "falhou", "cancelada"):
            return situacoes
    raise AssertionError(situacoes)  # pragma: no cover


def test_acompanhar_ate_concluir(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    _, _, tarefa = _tarefa(cen)
    with k.client.websocket_connect(WS) as conexao:
        conexao.send_json(_assinar(dojo, tarefa))
        primeira = conexao.receive_json()
        assert primeira == {"tipo": "tarefa", "tarefa": k.get(f"/dojos/{dojo}/tarefas/{tarefa}").json()}
        assert primeira["tarefa"]["situacao"] == "pendente"
        assert _trabalhador(cen.mundo).executar_uma()
        situacoes = _ate_encerrar(conexao)
        assert situacoes[-1] == "concluida" and set(situacoes) <= {"executando", "concluida"}

        # Encerrada, sai da lista: a próxima mensagem é a resposta a uma mensagem inválida.
        time.sleep(0.2)
        for invalida in ("x", "[1]", "{}", '{"outra": {}}', '{"assinar": {"tarefa_id": "y"}}', '{"assinar": "x"}'):
            conexao.send_text(invalida)
            assert conexao.receive_json() == {"tipo": "erro", "codigo": "mensagem-invalida"}, invalida


def test_assinatura_alheia_e_cancelada(cen: Midia, monkeypatch: pytest.MonkeyPatch) -> None:
    k, dojo, b = cen.a.kendoca, cen.a.id, cen.b.id
    _, _, tarefa = _tarefa(cen)
    _, _, segunda = _tarefa(cen, chave="c2")

    def recusa(pessoa: Pessoa, dojo_id: str, tarefa_id: str) -> str:
        with pessoa.client.websocket_connect(WS) as conexao:
            conexao.send_json(_assinar(dojo_id, tarefa_id))
            mensagem = conexao.receive_json()
        assert (mensagem["tipo"], mensagem["tarefa_id"]) == ("erro", tarefa_id)
        codigo: str = mensagem["codigo"]
        return codigo

    assert recusa(cen.kendoca2, dojo, tarefa) == "sem-permissao"
    assert recusa(cen.a.gestor, dojo, tarefa) == "sem-permissao"
    assert recusa(cen.b.kendoca, b, tarefa) == "nao-encontrado"
    assert recusa(k, dojo, str(uuid.uuid4())) == "nao-encontrado"
    assert _acoes(cen.mundo, dojo).count("acesso.negado") >= 2

    monkeypatch.setattr(ws, "MAX_ASSINATURAS", 1)
    with k.client.websocket_connect(WS) as conexao:
        conexao.send_json(_assinar(dojo, tarefa))
        assert conexao.receive_json()["tarefa"]["id"] == tarefa
        time.sleep(0.2)  # consultas sem mudança: nada é mandado, e a próxima mensagem é a resposta abaixo
        conexao.send_json(_assinar(dojo, segunda))
        assert conexao.receive_json() == {"tipo": "erro", "codigo": "assinaturas-demais"}
        conexao.send_json(_assinar(dojo, tarefa))  # a mesma de novo: não conta, e o estado volta
        assert conexao.receive_json()["tarefa"]["id"] == tarefa

        # Depois de cancelar a assinatura, a mudança da tarefa não chega.
        conexao.send_json({"cancelar_assinatura": {"tarefa_id": tarefa}})
        conexao.send_text("x")
        assert conexao.receive_json()["codigo"] == "mensagem-invalida"
        assert k.post(f"/dojos/{dojo}/tarefas/{tarefa}/cancelar").json()["situacao"] == "cancelada"
        time.sleep(0.2)
        conexao.send_text("x")
        assert conexao.receive_json()["codigo"] == "mensagem-invalida"


class _Vagas:
    """Admissão de teste: `livres` vagas e, depois, servidor ocupado (#131, X4)."""

    def __init__(self, livres: int) -> None:
        self.livres = livres

    @asynccontextmanager
    async def vaga(self) -> AsyncIterator[None]:
        if self.livres <= 0:
            raise ServidorOcupado
        self.livres -= 1
        yield


def test_servidor_ocupado(cen: Midia, monkeypatch: pytest.MonkeyPatch) -> None:
    k, dojo, app = cen.a.kendoca, cen.a.id, cen.mundo.app
    _, _, tarefa = _tarefa(cen)
    vagas = _Vagas(0)
    monkeypatch.setattr(app.state, "admissao", vagas)
    assert _fechado(k.client) == ws.INDISPONIVEL  # sem vaga na entrada

    # Com vaga só para a entrada, a consulta da assinatura fica para depois, e a conexão continua.
    vagas.livres = 1
    with k.client.websocket_connect(WS) as conexao:
        conexao.send_json(_assinar(dojo, tarefa))
        time.sleep(0.2)
        conexao.send_text("x")
        assert conexao.receive_json() == {"tipo": "erro", "codigo": "mensagem-invalida"}


def test_sessao_revogada(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    _, _, tarefa = _tarefa(cen)
    with k.client.websocket_connect(WS) as conexao:
        conexao.send_json(_assinar(dojo, tarefa))
        assert conexao.receive_json()["tarefa"]["situacao"] == "pendente"
        cen.mundo.sql("UPDATE app.sessao_usuario SET revogada_em = now()")
        with pytest.raises(WebSocketDisconnect) as fim:
            conexao.receive_json()
    assert fim.value.code == ws.NAO_AUTENTICADO


def test_pelo_uvicorn(cen: Midia) -> None:
    """O WebSocket pelo servidor de verdade: sem biblioteca de WebSocket, o uvicorn responderia 404 a qualquer upgrade.
    Aqui a recusa vem da rota (sem `Origin`, antes do aceite), que o uvicorn devolve como 403."""
    import socket
    import threading

    import uvicorn
    from websockets.exceptions import InvalidStatus
    from websockets.sync.client import connect

    with socket.socket() as livre:
        livre.bind(("127.0.0.1", 0))
        porta = livre.getsockname()[1]
    servidor = uvicorn.Server(uvicorn.Config(cen.mundo.app, host="127.0.0.1", port=porta, log_level="warning"))
    linha = threading.Thread(target=servidor.run, daemon=True)
    linha.start()
    try:
        for _ in range(100):
            if servidor.started:
                break
            time.sleep(0.05)
        with pytest.raises(InvalidStatus) as recusa, connect(f"ws://127.0.0.1:{porta}{V1}/ws", open_timeout=5):
            pass  # pragma: no cover
        assert recusa.value.response.status_code == 403
    finally:
        servidor.should_exit = True
        linha.join(timeout=10)
