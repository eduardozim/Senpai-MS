"""Transmissão ao vivo dos keypoints (F08-06a, #223; decisões L3 a L8), contra o PostgreSQL.

O cenário é o de `test_api_midia`: dois dojos, o kendoca de A transmite. Os quadros são sintéticos; o relógio da API
fica parado, e os instantes da captura são montados a partir dele.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import test_api_midia
from fastapi.testclient import TestClient
from poses_sinteticas import OUTROS_PESOS, quadro
from starlette.websockets import WebSocketDisconnect
from test_api_dojos import V1, Pessoa, _codigo
from test_api_midia import Midia, _acoes, _declarar, _sessao, consentir
from test_api_ws import _Vagas

from senpai_backend import cli
from senpai_backend.api.rotas import transmissoes as rotas
from senpai_backend.api.rotas import ws
from senpai_backend.midia import poses, transmissoes
from senpai_backend.midia.erros import ErroMidia
from senpai_backend.models.dominio import Transmissao

pytestmark = pytest.mark.postgres

mundo = test_api_midia.mundo
cen = test_api_midia.cen


# --- Auxiliares --------------------------------------------------------------------------------------------------


@contextmanager
def _trocar(estado: Any, nome: str, valor: Any) -> Iterator[None]:
    """Troca um atributo de `app.state` e devolve no fim (o `monkeypatch` tenta apagá-lo, e o `State` recusa)."""
    antes = getattr(estado, nome)
    setattr(estado, nome, valor)
    try:
        yield
    finally:
        setattr(estado, nome, antes)


def _url(transmissao: str, dojo: str) -> str:
    return f"wss://testserver{V1}/ws/transmissoes/{transmissao}?dojo_id={dojo}"  # `wss`: o cookie é `Secure`


def abrir(pessoa: Pessoa, dojo: str, sessao: str) -> str:
    r = pessoa.post(f"/dojos/{dojo}/sessoes/{sessao}/transmissoes")
    assert r.status_code == 201, r.text
    transmissao: str = r.json()["id"]
    return transmissao


def _agora_ms(cen: Midia) -> int:
    return int(cen.mundo.relogio.agora.timestamp() * 1000)


def lote(numero: int, quadros: list[dict[str, Any]], inicio_ms: int, **extra: Any) -> dict[str, Any]:
    """Um lote com o instante da captura de cada quadro: o início da câmera mais o `timestamp_ms` dele."""
    capturados = [inicio_ms + round(q["timestamp_ms"]) for q in quadros]
    return {"tipo": "lote", "numero": numero, "quadros": quadros, "capturados_ms": capturados} | extra


def _ndjson(quadros: list[dict[str, Any]]) -> bytes:
    return b"".join(
        json.dumps(q, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode() + b"\n" for q in quadros
    )


def _fechado(conexao: Any) -> int:
    with pytest.raises(WebSocketDisconnect) as fim:
        conexao.receive_json()
    return fim.value.code


def _recusado(cliente: TestClient, transmissao: str, dojo: str) -> int:
    with pytest.raises(WebSocketDisconnect) as fim, cliente.websocket_connect(_url(transmissao, dojo)):
        pass  # pragma: no cover - a conexão fecha antes de aceitar
    return fim.value.code


def _ver(pessoa: Pessoa, dojo: str, transmissao: str) -> dict[str, Any]:
    r = pessoa.get(f"/dojos/{dojo}/transmissoes/{transmissao}")
    assert r.status_code == 200, r.text
    corpo: dict[str, Any] = r.json()
    return corpo


def _pasta(cen: Midia, dojo: str, transmissao: str) -> Path:
    return cen.pasta / "dojos" / dojo / "transmissoes" / transmissao


def transmitir(cen: Midia, pessoa: Pessoa, dojo: str, sessao: str, quadros: list[dict[str, Any]]) -> str:
    """Abre uma transmissão e manda um lote, sem concluir: fica aberta, com um pedaço no armazenamento."""
    transmissao = abrir(pessoa, dojo, sessao)
    with pessoa.client.websocket_connect(_url(transmissao, dojo)) as conexao:
        assert conexao.receive_json()["tipo"] == "estado"
        conexao.send_json(lote(0, quadros, _agora_ms(cen) - 1000))
        confirmado = conexao.receive_json()
        assert confirmado["tipo"] == "confirmado", confirmado
    return transmissao


# --- Fluxo completo ------------------------------------------------------------------------------------------------


def test_duas_cameras_com_video(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    consentir(k, dojo)
    sessao = _sessao(k, dojo, "luta")
    primeira, segunda = abrir(k, dojo, sessao), abrir(k, dojo, sessao)
    aberta = _ver(k, dojo, primeira)
    assert aberta["situacao"] == "aberta" and aberta["ultimo_quadro"] is None and aberta["inicio_em"] is None
    assert aberta["metricas"] == {
        "recebidos": 0,
        "descartados": 0,
        "pulados": 0,
        "reconexoes": 0,
        "latencia_p50_ms": None,
        "latencia_p95_ms": None,
        "fps": None,
    }
    agora = _agora_ms(cen)
    inicio = agora - 2000
    quadros = [quadro(i) for i in range(15)]

    with k.client.websocket_connect(_url(primeira, dojo)) as conexao:
        assert conexao.receive_json() == {
            "tipo": "estado",
            "transmissao_id": primeira,
            "situacao": "aberta",
            "quadros": 0,
            "ultimo_quadro": None,
        }
        conexao.send_json({"tipo": "relogio", "cliente_ms": 123.5})
        assert conexao.receive_json() == {"tipo": "relogio", "cliente_ms": 123.5, "servidor_ms": agora}
        conexao.send_json(lote(1, quadros[:10], inicio, descartados=2, pulados=1))
        assert conexao.receive_json() == {"tipo": "confirmado", "numero": 1, "quadros": 10, "ultimo_quadro": 9}
        # O reenvio dos quadros 5 a 9 (como depois de uma reconexão) é ignorado; os contadores não voltam.
        conexao.send_json(lote(2, quadros[5:], inicio, descartados=1))
        assert conexao.receive_json() == {"tipo": "confirmado", "numero": 2, "quadros": 15, "ultimo_quadro": 14}
        conexao.send_json(lote(3, quadros[10:], inicio))  # só repetidos: nenhum pedaço novo
        assert conexao.receive_json()["quadros"] == 15
        assert sorted(p.name for p in _pasta(cen, dojo, primeira).iterdir()) == ["00000000", "00000001"]
        video = _declarar(k, dojo, sessao, b"\x00" * 10)["video"]["id"]  # gravado junto, ainda pendente
        conexao.send_json({"tipo": "fim", "video_id": video})
        concluida = conexao.receive_json()
        assert concluida["tipo"] == "concluida"
        assert _fechado(conexao) == 1000

    pose = concluida["pose_id"]
    [(video_id, sha256, total, deslocamento)] = cen.mundo.sql(
        "SELECT p.video_id::text, p.sha256, p.quadros, v.deslocamento_ms FROM app.pose_ref AS p "
        "JOIN app.video AS v ON v.id = p.video_id WHERE p.id = :p",
        p=pose,
    )
    assert (video_id, total, deslocamento) == (video, 15, Decimal(0))  # a primeira câmera é a referência
    assert sha256 == hashlib.sha256(_ndjson(quadros)).hexdigest()  # o mesmo NDJSON, pelos pedaços
    assert not _pasta(cen, dojo, primeira).exists()
    fim = _ver(k, dojo, primeira)
    assert (fim["situacao"], fim["pose_id"], fim["video_id"], fim["erro"]) == ("concluida", pose, video, None)
    assert fim["encerrada_em"] is not None and fim["ultimo_quadro"] == 14
    m = fim["metricas"]
    assert (m["recebidos"], m["descartados"], m["pulados"], m["reconexoes"], m["fps"]) == (15, 2, 1, 0, 30.03)
    # Latência da captura à chegada: de 2000 ms (quadro 0) a 1534 ms (quadro 14), em faixas de 10 ms.
    assert m["latencia_p50_ms"] == 1770.0 and m["latencia_p95_ms"] == 2010.0

    # A segunda câmera começou 2,5 s depois: o vídeo dela fica 2500 ms à frente no relógio comum (L5).
    outra = [quadro(i, source_id="camera-2") for i in range(3)]
    with k.client.websocket_connect(_url(segunda, dojo)) as conexao:
        conexao.receive_json()
        conexao.send_json(lote(0, outra, inicio + 2500))
        conexao.receive_json()
        video2 = _declarar(k, dojo, sessao, b"\x01" * 10)["video"]["id"]
        conexao.send_json({"tipo": "fim", "video_id": video2})
        assert conexao.receive_json()["tipo"] == "concluida"
    assert cen.mundo.sql("SELECT deslocamento_ms FROM app.video WHERE id = :v", v=video2) == [(Decimal("2500.000"),)]
    detalhe = k.get(f"/dojos/{dojo}/sessoes/{sessao}").json()
    assert {p["video_id"] for p in detalhe["poses"]} == {video, video2}
    acoes = _acoes(cen.mundo, dojo)
    assert acoes.count("transmissao.iniciada") == 2 and acoes.count("transmissao.concluida") == 2
    assert acoes.count("pose.enviada") == 2


def test_sem_video_e_retomada(cen: Midia) -> None:
    """Sem gravação, a pose fica sem vídeo (L6). A reconexão continua do último quadro aceito (L3)."""
    k, dojo = cen.a.kendoca, cen.a.id
    consentir(k, dojo)
    sessao = _sessao(k, dojo)
    transmissao = abrir(k, dojo, sessao)
    quadros = [quadro(i) for i in range(8)]
    inicio = _agora_ms(cen) - 500
    with k.client.websocket_connect(_url(transmissao, dojo)) as conexao:
        conexao.receive_json()
        conexao.send_json(lote(0, quadros[:5], inicio))
        assert conexao.receive_json()["ultimo_quadro"] == 4
    with k.client.websocket_connect(_url(transmissao, dojo)) as conexao:
        assert conexao.receive_json()["ultimo_quadro"] == 4
        conexao.send_json({"tipo": "retomar"})
        assert conexao.receive_json() | {"tipo": None} == {
            "tipo": None,
            "transmissao_id": transmissao,
            "situacao": "aberta",
            "quadros": 5,
            "ultimo_quadro": 4,
        }
        conexao.send_json(lote(1, quadros[3:], inicio))
        assert conexao.receive_json()["quadros"] == 8
        conexao.send_json({"tipo": "fim"})
        pose = conexao.receive_json()["pose_id"]
    assert cen.mundo.sql("SELECT video_id, quadros FROM app.pose_ref WHERE id = :p", p=pose) == [(None, 8)]
    assert _ver(k, dojo, transmissao)["metricas"]["reconexoes"] == 1


# --- Falhas e limites ----------------------------------------------------------------------------------------------


def test_quadro_invalido_encerra(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    consentir(k, dojo)
    sessao = _sessao(k, dojo)
    inicio = _agora_ms(cen)

    def falha(quadros: list[Any], capturados: list[int] | None = None, anteriores: int = 0) -> dict[str, Any]:
        transmissao = abrir(k, dojo, sessao)
        with k.client.websocket_connect(_url(transmissao, dojo)) as conexao:
            conexao.receive_json()
            if anteriores:
                conexao.send_json(lote(0, [quadro(i) for i in range(anteriores)], inicio))
                conexao.receive_json()
            mensagem = {"tipo": "lote", "numero": 1, "quadros": quadros}
            mensagem["capturados_ms"] = capturados or [inicio] * len(quadros)
            conexao.send_json(mensagem)
            erro = conexao.receive_json()
            assert _fechado(conexao) == rotas.ENCERRADA
        assert not _pasta(cen, dojo, transmissao).exists()
        visto = _ver(k, dojo, transmissao)
        assert (visto["situacao"], visto["erro"]) == ("falhou", erro["codigo"])
        # Encerrada: a conexão seguinte é aceita só para avisar.
        with k.client.websocket_connect(_url(transmissao, dojo)) as conexao:
            assert conexao.receive_json() == {"tipo": "erro", "codigo": "transmissao-encerrada"}
            assert _fechado(conexao) == rotas.ENCERRADA
        return erro

    assert falha([quadro(0, pesos=OUTROS_PESOS)]) == {
        "tipo": "erro",
        "codigo": "pose-modelo-nao-aprovado",
        "motivo": "modelo",
        "quadro": 0,
    }
    assert falha([quadro(5, source_id="outra")], anteriores=3)["motivo"] == "source_id"
    assert falha([{"frame_index": 0}])["motivo"] == "esquema"
    assert falha([quadro(0, timestamp_ms=10)], capturados=[5])["motivo"] == "tempo"  # início antes de 1970
    assert falha([quadro(0, persons=[{"x": "y" * poses.LINHA_MAXIMA}])])["motivo"] == "linha-longa"


def test_mensagens_invalidas_nao_encerram(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    consentir(k, dojo)
    transmissao = abrir(k, dojo, _sessao(k, dojo))
    um = [quadro(0)]
    with k.client.websocket_connect(_url(transmissao, dojo)) as conexao:
        conexao.receive_json()
        for invalida in (
            "x",
            "[]",
            "{}",
            '{"tipo": "outro"}',
            '{"tipo": "relogio", "cliente_ms": NaN}',
            json.dumps({"tipo": "lote", "numero": 0, "quadros": um, "capturados_ms": []}),
            json.dumps({"tipo": "lote", "numero": 0, "quadros": um, "capturados_ms": [-1]}),
            json.dumps({"tipo": "lote", "numero": 0, "quadros": um, "capturados_ms": [True]}),
            json.dumps({"tipo": "lote", "numero": -1, "quadros": um, "capturados_ms": [1]}),
            json.dumps({"tipo": "lote", "numero": 0, "quadros": [{}] * 301, "capturados_ms": [1] * 301}),
            json.dumps({"tipo": "fim", "video_id": "x"}),
        ):
            conexao.send_text(invalida)
            assert conexao.receive_json() == {"tipo": "erro", "codigo": "mensagem-invalida"}, invalida
        conexao.send_json(lote(0, um, _agora_ms(cen)))
        assert conexao.receive_json()["quadros"] == 1


def test_fim_com_video_que_nao_serve(cen: Midia) -> None:
    """Erro do vídeo no fim não encerra: a pessoa conclui de novo, sem ele. Sem quadros, o fim falha."""
    k, dojo = cen.a.kendoca, cen.a.id
    consentir(k, dojo)
    sessao, outra_sessao = _sessao(k, dojo, "luta"), _sessao(k, dojo, "luta")
    transmissao = abrir(k, dojo, sessao)
    alheio = _declarar(k, dojo, outra_sessao, b"\x02" * 10)["video"]["id"]
    grande = _declarar(k, dojo, sessao, b"\x03" * 10, largura=1280, altura=720)["video"]["id"]
    descartado = _declarar(k, dojo, sessao, b"\x04" * 10)["video"]["id"]
    assert k.delete(f"/dojos/{dojo}/videos/{descartado}").status_code == 204
    with k.client.websocket_connect(_url(transmissao, dojo)) as conexao:
        conexao.receive_json()
        conexao.send_json(lote(0, [quadro(0)], _agora_ms(cen)))
        conexao.receive_json()
        for video, erro in (
            (alheio, {"codigo": "nao-encontrado"}),
            (str(uuid.uuid4()), {"codigo": "nao-encontrado"}),
            (grande, {"codigo": "pose-invalida", "motivo": "dimensoes"}),
            (descartado, {"codigo": "video-indisponivel"}),
        ):
            conexao.send_json({"tipo": "fim", "video_id": video})
            assert conexao.receive_json() == {"tipo": "erro"} | erro
        conexao.send_json({"tipo": "fim"})
        assert conexao.receive_json()["tipo"] == "concluida"

    vazia = abrir(k, dojo, sessao)
    with k.client.websocket_connect(_url(vazia, dojo)) as conexao:
        conexao.receive_json()
        conexao.send_json({"tipo": "fim"})
        assert conexao.receive_json() == {"tipo": "erro", "codigo": "pose-invalida", "motivo": "vazio", "quadro": 0}
        assert _fechado(conexao) == rotas.ENCERRADA
    assert _ver(k, dojo, vazia)["situacao"] == "falhou"


def test_cancelar(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    consentir(k, dojo)
    sessao = _sessao(k, dojo)
    pelo_ws = transmitir(cen, k, dojo, sessao, [quadro(0)])
    assert _pasta(cen, dojo, pelo_ws).exists()
    with k.client.websocket_connect(_url(pelo_ws, dojo)) as conexao:
        conexao.receive_json()
        conexao.send_json({"tipo": "cancelar"})
        assert conexao.receive_json() == {"tipo": "cancelada"}
        assert _fechado(conexao) == 1000
    assert not _pasta(cen, dojo, pelo_ws).exists()

    pela_api = transmitir(cen, k, dojo, sessao, [quadro(0)])
    r = k.post(f"/dojos/{dojo}/transmissoes/{pela_api}/cancelar")
    assert r.status_code == 200 and r.json()["situacao"] == "cancelada"
    assert not _pasta(cen, dojo, pela_api).exists()
    assert _codigo(k.post(f"/dojos/{dojo}/transmissoes/{pela_api}/cancelar")) == "transmissao-encerrada"
    assert _acoes(cen.mundo, dojo).count("transmissao.cancelada") == 2
    assert cen.mundo.sql("SELECT count(*) FROM app.pose_ref") == [(0,)]


def test_limites(cen: Midia, monkeypatch: pytest.MonkeyPatch) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    consentir(k, dojo)
    sessao = _sessao(k, dojo, "luta")
    abertas = [abrir(k, dojo, sessao) for _ in range(4)]
    assert _codigo(k.post(f"/dojos/{dojo}/sessoes/{sessao}/transmissoes")) == "limite-transmissoes"
    # Parada há mais de 10 minutos: não conta, e é abandonada na próxima mensagem.
    cen.mundo.sql(
        "UPDATE app.transmissao SET atualizada_em = :t WHERE id = :i",
        t=cen.mundo.relogio.agora - timedelta(minutes=11),
        i=abertas[0],
    )
    abrir(k, dojo, sessao)
    with k.client.websocket_connect(_url(abertas[0], dojo)) as conexao:
        assert conexao.receive_json() == {"tipo": "erro", "codigo": "transmissao-encerrada"}
    assert _ver(k, dojo, abertas[0])["situacao"] == "abandonada"

    # NDJSON acima do limite: encerra.
    monkeypatch.setattr(poses, "DESCOMPRIMIDO_MAXIMO", 100)
    with k.client.websocket_connect(_url(abertas[1], dojo)) as conexao:
        conexao.receive_json()
        conexao.send_json(lote(0, [quadro(0)], _agora_ms(cen)))
        assert conexao.receive_json() == {"tipo": "erro", "codigo": "objeto-grande"}
        assert _fechado(conexao) == rotas.ENCERRADA

    # Sem os pesos aprovados (a configuração mudou): recusa sem encerrar.
    config = cen.mundo.app.state.config
    sem_pesos = dataclasses.replace(config, midia=dataclasses.replace(config.midia, pesos=frozenset()))
    with k.client.websocket_connect(_url(abertas[2], dojo)) as conexao:
        conexao.receive_json()
        with _trocar(cen.mundo.app.state, "config", sem_pesos):
            for mensagem in (lote(0, [quadro(0)], _agora_ms(cen)), {"tipo": "fim"}):
                conexao.send_json(mensagem)
                assert conexao.receive_json() == {"tipo": "erro", "codigo": "pose-nao-configurada"}
            assert _codigo(k.post(f"/dojos/{dojo}/sessoes/{sessao}/transmissoes")) == "pose-nao-configurada"
    assert _ver(k, dojo, abertas[2])["situacao"] == "aberta"

    # Sem o consentimento de serviço vigente, não abre.
    k2 = cen.kendoca2
    assert _codigo(k2.post(f"/dojos/{dojo}/sessoes/{_sessao(k2, dojo)}/transmissoes")) == "consentimento-ausente"


def test_inatividade_e_limpeza(cen: Midia, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    consentir(k, dojo)
    sessao = _sessao(k, dojo)
    parada = transmitir(cen, k, dojo, sessao, [quadro(0)])
    ativa = transmitir(cen, k, dojo, sessao, [quadro(0)])

    with _trocar(cen.mundo.app.state, "ws_inatividade", 0.05), k.client.websocket_connect(_url(ativa, dojo)) as c:
        c.receive_json()
        assert _fechado(c) == rotas.INATIVA

    cen.mundo.sql("UPDATE app.transmissao SET atualizada_em = now() - interval '11 minutes' WHERE id = :i", i=parada)
    monkeypatch.setenv("SENPAI_OBJETOS_DIR", str(cen.pasta))
    capsys.readouterr()
    assert cli.main(["objetos", "limpar"]) == 0
    assert "transmissões abandonadas: 1" in capsys.readouterr().out
    assert not _pasta(cen, dojo, parada).exists() and _pasta(cen, dojo, ativa).exists()
    situacoes = dict(cen.mundo.sql("SELECT id::text, situacao FROM app.transmissao"))
    assert situacoes == {parada: "abandonada", ativa: "aberta"}


# --- Acesso --------------------------------------------------------------------------------------------------------


def test_acesso(cen: Midia) -> None:
    k, dojo, app = cen.a.kendoca, cen.a.id, cen.mundo.app
    consentir(k, dojo)
    sessao = _sessao(k, dojo)
    transmissao = abrir(k, dojo, sessao)

    # HTTP: só o titular da sessão; outro dojo não vê.
    assert _codigo(cen.kendoca2.post(f"/dojos/{dojo}/sessoes/{sessao}/transmissoes")) == "sem-permissao"
    assert _codigo(cen.a.professor.get(f"/dojos/{dojo}/transmissoes/{transmissao}")) == "sem-permissao"
    assert _codigo(cen.kendoca2.get(f"/dojos/{dojo}/transmissoes/{transmissao}")) == "sem-permissao"
    assert _codigo(cen.b.kendoca.get(f"/dojos/{dojo}/transmissoes/{transmissao}")) == "nao-encontrado"
    assert _codigo(cen.b.kendoca.get(f"/dojos/{cen.b.id}/transmissoes/{transmissao}")) == "nao-encontrado"
    assert _codigo(k.get(f"/dojos/{dojo}/transmissoes/{uuid.uuid4()}")) == "nao-encontrado"

    # WebSocket: origem, sessão, transmissão alheia e configuração.
    sem_origem = TestClient(app, base_url="https://testserver", cookies=k.client.cookies)
    assert _recusado(sem_origem, transmissao, dojo) == ws.RECUSADO
    assert _recusado(cen.mundo.cliente(), transmissao, dojo) == ws.NAO_AUTENTICADO
    assert _recusado(cen.kendoca2.client, transmissao, dojo) == ws.RECUSADO
    assert _recusado(cen.b.kendoca.client, transmissao, dojo) == ws.RECUSADO
    assert _recusado(cen.b.kendoca.client, transmissao, cen.b.id) == ws.RECUSADO
    assert _acoes(cen.mundo, dojo).count("acesso.negado") >= 5
    with _trocar(app.state, "admissao", _Vagas(0)):
        assert _recusado(k.client, transmissao, dojo) == ws.INDISPONIVEL
    # Entra e, depois, servidor ocupado.
    with _trocar(app.state, "admissao", _Vagas(1)), k.client.websocket_connect(_url(transmissao, dojo)) as conexao:
        conexao.receive_json()
        conexao.send_json({"tipo": "retomar"})
        assert conexao.receive_json() == {"tipo": "erro", "codigo": "servidor-ocupado"}
    with _trocar(app.state, "armazenamento", None):
        assert _recusado(k.client, transmissao, dojo) == ws.INDISPONIVEL
        assert _codigo(k.get(f"/dojos/{dojo}/transmissoes/{transmissao}")) == "armazenamento-nao-configurado"

    # Sessão encerrada no meio: a mensagem seguinte fecha com 4401.
    with k.client.websocket_connect(_url(transmissao, dojo)) as conexao:
        conexao.receive_json()
        assert k.post("/auth/logout").status_code == 204
        conexao.send_json({"tipo": "retomar"})
        assert _fechado(conexao) == ws.NAO_AUTENTICADO


# --- Unidade -------------------------------------------------------------------------------------------------------


def test_metricas_e_auxiliares() -> None:
    t = Transmissao(quadros=0, descartados=0, pulados=0, conexoes=0, latencias={}, estado=None)
    assert transmissoes.metricas(t) == transmissoes.Metricas(0, 0, 0, 0, None, None, None)
    estado = {"primeiro": {}, "anterior": {"frame_index": 0, "timestamp_ms": 5}, "inicio_ms": 5}
    parada = Transmissao(quadros=2, descartados=0, pulados=0, conexoes=3, latencias={"0": 1, "1000": 1}, estado=estado)
    assert transmissoes.metricas(parada) == transmissoes.Metricas(2, 0, 0, 2, 10.0, 10010.0, None)  # duração zero
    with pytest.raises(ErroMidia, match="pose-invalida"):
        transmissoes._linha({"x": float("nan")})
    assert not transmissoes._repetido({"frame_index": True}, 5)
    assert not transmissoes._repetido([], 5)
    assert transmissoes._repetido({"frame_index": 5}, 5) and not transmissoes._repetido({"frame_index": 0}, None)
    assert not transmissoes.instante_valido(True) and not transmissoes.instante_valido(-1)
