"""Fila, tarefas, análises e histórico pela API, contra o PostgreSQL (F06-06, #114; decisões S1 a S10).

O mesmo cenário da F06-05: dois dojos, A e B, e um segundo kendoca em A. A API e o trabalhador conectam com o papel
de teste da aplicação, sujeito ao RLS; o trabalhador roda no próprio teste (`executar_uma`). Os keypoints são as
lutas sintéticas do ai-engine; os perfis, os do legado, registrados como versão 1.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from analises_sinteticas import PERFIS_LEGADO, PESOS_CENA, ndjson, quadros_luta
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError
from test_api_dojos import V1, Mundo, Pessoa, _codigo, _dojo
from test_api_midia import Midia, _acoes, _declarar, _enviar, _poses, _sessao, consentir, mundo_sql_um

from senpai_backend.analises import fila, motor, perfis
from senpai_backend.analises.erros import ErroAnalise
from senpai_backend.midia.config import ConfigMidia

pytestmark = pytest.mark.postgres

APROVADOR = "responsável pelo produto"
LUTA = ndjson(quadros_luta(1))


@pytest.fixture
def mundo(legado_engine: Engine, papel_app: tuple[str, str], tmp_path: Path) -> Iterator[Mundo]:
    config = ConfigMidia(objetos_dir=tmp_path / "objetos", pesos=frozenset({PESOS_CENA}))
    m = Mundo(legado_engine, papel_app, tmp_path, midia=config)
    m.app.state.ws_intervalo = 0.05
    try:
        yield m
    finally:
        m.app.state.engine.dispose()


@pytest.fixture
def cen(mundo: Mundo, tmp_path: Path) -> Midia:
    admin = mundo.pessoa("admin", admin=True)
    a, b = _dojo(mundo, admin, "a"), _dojo(mundo, admin, "b")
    kendoca2 = mundo.pessoa("kendoca2a")
    mundo.convidar(a.gestor, a.id, kendoca2, "kendoca")
    perfis.registrar(mundo.engine, perfis.ler_legado(PERFIS_LEGADO), APROVADOR, date(2026, 12, 15))
    return Midia(mundo, admin, a, b, mundo.pessoa("fora"), tmp_path / "objetos", kendoca2)


def _trabalhador(mundo: Mundo) -> fila.Trabalhador:
    return fila.Trabalhador(mundo.app.state.sessoes, mundo.app.state.armazenamento, mundo.relogio)


def _pedir(pessoa: Pessoa, dojo: str, sessao: str, corpo: dict[str, Any], chave: str | None = "c1") -> httpx.Response:
    headers = {} if chave is None else {"Idempotency-Key": chave}
    return pessoa.client.post(f"{V1}/dojos/{dojo}/sessoes/{sessao}/analises", json=corpo, headers=headers)


def _pose(pessoa: Pessoa, dojo: str, sessao: str, corpo: bytes = LUTA, video: str | None = None) -> str:
    consentir(pessoa, dojo)  # keypoints exigem o consentimento de serviço (F06-07c2, P4)
    r = _poses(pessoa, dojo, sessao, corpo, params=None if video is None else {"video_id": video})
    assert r.status_code == 201, r.text
    pose: str = r.json()["id"]
    return pose


def _tarefa(cen: Midia, tipo: str = "luta", chave: str = "c1", **corpo: Any) -> tuple[str, str, str]:
    """Sessão, pose e tarefa pendente do kendoca de A."""
    k, dojo = cen.a.kendoca, cen.a.id
    sessao = _sessao(k, dojo, tipo)
    pose = _pose(k, dojo, sessao)
    r = _pedir(k, dojo, sessao, {"pose_id": pose, **corpo}, chave)
    assert r.status_code == 202, r.text
    return sessao, pose, r.json()["id"]


def _situacao(mundo: Mundo, tarefa: str) -> tuple[Any, ...]:
    return mundo_sql_um(mundo, f"SELECT situacao, erro, tentativas FROM app.tarefa WHERE id = '{tarefa}'")


# --- Fluxo completo ---------------------------------------------------------------------------------------------


def test_fluxo_luta(cen: Midia, capsys: pytest.CaptureFixture[str]) -> None:
    k, dojo, mundo = cen.a.kendoca, cen.a.id, cen.mundo
    sessao = _sessao(k, dojo, "luta")
    dados = b"\x00\x00\x00\x18ftypisom" + bytes(40_000)
    envio = _declarar(k, dojo, sessao, dados, largura=320, altura=180)  # as dimensões das cenas sintéticas
    assert _enviar(k, envio["envio"]["url"], dados).status_code == 204
    video = envio["video"]["id"]
    assert k.post(f"/dojos/{dojo}/videos/{video}/concluir").status_code == 200
    pose = _pose(k, dojo, sessao, video=video)
    corpo = {"pose_id": pose}
    r = _pedir(k, dojo, sessao, corpo)
    assert r.status_code == 202, r.text
    tarefa = r.json()
    assert (tarefa["situacao"], tarefa["perfil"], tarefa["progresso"], tarefa["total"]) == (
        "pendente",
        "normal",
        0,
        277,
    )
    assert (tarefa["sessao_id"], tarefa["pose_id"], tarefa["analise_id"]) == (sessao, pose, None)

    # Idempotência (S4): o mesmo pedido devolve a mesma tarefa; outro pedido com a mesma chave, 409.
    r = _pedir(k, dojo, sessao, corpo)
    assert r.status_code == 200 and r.json()["id"] == tarefa["id"]
    assert _codigo(_pedir(k, dojo, sessao, {**corpo, "perfil": "rigido"})) == "idempotencia-conflito"
    assert k.get(f"/dojos/{dojo}/tarefas/{tarefa['id']}").json()["situacao"] == "pendente"

    fila.configurar_log()
    capsys.readouterr()
    assert _trabalhador(mundo).executar_uma() is True
    assert _trabalhador(mundo).executar_uma() is False
    feita = k.get(f"/dojos/{dojo}/tarefas/{tarefa['id']}").json()
    assert (feita["situacao"], feita["progresso"], feita["tentativas"], feita["erro"]) == ("concluida", 277, 1, None)
    assert feita["iniciada_em"] and feita["concluida_em"]

    analise = k.get(f"/dojos/{dojo}/analises/{feita['analise_id']}").json()
    assert (analise["sessao_id"], analise["video_id"], analise["pose_id"]) == (sessao, video, pose)
    assert analise["esquema"] == "match-analysis.v1" and analise["modelo_sha256"] == PESOS_CENA
    assert analise["perfil"] == {"nome": "normal", "versao": 1, "aprovado_em": "2026-12-15"}
    documento = analise["documento"]
    assert documento["flags"] == ["sem_imagem"] and documento["read"]["container_fps"] == 29.97
    assert documento["counts"] == {"VALIDO": 1, "INVALIDO": 1, "INCONCLUSIVO": 0, "INDETERMINADO": 0}
    assert APROVADOR not in str(analise)

    eventos = k.get(f"/dojos/{dojo}/analises/{feita['analise_id']}/eventos").json()
    assert [e["tipo"] for e in eventos] == ["golpe", "golpe"]
    assert sorted(e["avaliacao"]["veredito"] for e in eventos) == ["INVALIDO", "VALIDO"]
    for evento, golpe in zip(eventos, documento["strikes"], strict=True):
        assert evento["quadro"] == golpe["evaluation"]["frames"]["impact"]
        assert evento["avaliacao"]["documento"] == golpe["evaluation"]
        assert evento["dados"]["evaluation_id"] == golpe["evaluation"]["evaluation_id"]

    [item] = k.get(f"/dojos/{dojo}/historico").json()
    assert item["analise_id"] == feita["analise_id"] and item["avisos"] == ["sem_imagem"]
    assert item["treino"] is None
    assert item["contagem"]["VALIDO"] == 1 and item["perfil"]["nome"] == "normal"
    assert [s["id"] for s in k.get(f"/dojos/{dojo}/sessoes").json()] == [sessao]

    # A avaliação não aceita UPDATE (PR-04).
    with pytest.raises(Exception, match="não aceita UPDATE"):
        mundo.sql("UPDATE app.avaliacao SET veredito = 'VALIDO'")

    acoes = [a for a in _acoes(mundo, dojo) if a.startswith(("analise.", "tarefa."))]
    assert acoes == ["analise.solicitada", "analise.concluida"]
    log = capsys.readouterr().out
    assert f'"tarefa_id": "{tarefa["id"]}"' in log and '"situacao": "concluida"' in log
    assert k.email not in log and pose not in log


def test_reprocessar_com_outro_perfil(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao, pose, primeira = _tarefa(cen)
    r = _pedir(k, dojo, sessao, {"pose_id": pose, "perfil": "rigido"}, "c2")
    assert r.status_code == 202 and r.json()["perfil"] == "rigido"
    trabalhador = _trabalhador(cen.mundo)
    assert trabalhador.executar_uma() and trabalhador.executar_uma()
    historico = k.get(f"/dojos/{dojo}/historico").json()
    assert sorted(h["perfil"]["nome"] for h in historico) == ["normal", "rigido"]
    assert len({h["analise_id"] for h in historico}) == 2
    # Paginação.
    [mais_nova] = k.get(f"/dojos/{dojo}/historico?limite=1").json()
    assert mais_nova == historico[0]
    assert (
        k.client.get(f"{V1}/dojos/{dojo}/historico", params={"antes": historico[0]["criada_em"]}).json()
        == (historico[1:])
    )
    assert primeira != r.json()["id"]


def test_historico_filtros_e_cursor(cen: Midia) -> None:
    """Filtros de tipo e período e o cursor com desempate pelo ID (F07-07a, #154; FF2)."""
    k, dojo, mundo = cen.a.kendoca, cen.a.id, cen.mundo
    trechos = [{"inicio_ms": 0, "fim_ms": 4000, "modalidade": "kihon"}]
    _tarefa(cen, "luta", "l1")
    _tarefa(cen, "luta", "l2")
    _tarefa(cen, "treino", "t1", trechos_ms=trechos)
    trabalhador = _trabalhador(mundo)
    assert trabalhador.executar_uma() and trabalhador.executar_uma() and trabalhador.executar_uma()
    # As duas lutas no mesmo instante; o treino um minuto antes.
    mesmo = mundo.relogio.agora
    mundo.sql(
        "UPDATE app.analise SET criada_em = :em WHERE esquema = 'match-analysis.v1' AND dojo_id = :d", em=mesmo, d=dojo
    )
    mundo.sql(
        "UPDATE app.analise SET criada_em = :em WHERE esquema = 'training-analysis.v1' AND dojo_id = :d",
        em=mesmo - timedelta(minutes=1),
        d=dojo,
    )

    def listar(**params: Any) -> list[dict[str, Any]]:
        r = k.client.get(f"{V1}/dojos/{dojo}/historico", params=params)
        assert r.status_code == 200, r.text
        itens: list[dict[str, Any]] = r.json()
        return itens

    todos = listar()
    assert [h["esquema"] for h in todos] == ["match-analysis.v1", "match-analysis.v1", "training-analysis.v1"]
    assert todos[0]["analise_id"] > todos[1]["analise_id"]  # mesmo instante: o ID desempata, do maior ao menor

    # Tipo.
    assert [h["analise_id"] for h in listar(esquema="match-analysis.v1")] == [h["analise_id"] for h in todos[:2]]
    [treino] = listar(esquema="training-analysis.v1")
    assert treino == todos[2]
    # `tipo` junta a luta de um ângulo e a fundida (F08-05b, R4).
    assert listar(tipo="luta") == todos[:2]
    assert listar(tipo="treino") == todos[2:]
    assert listar(tipo="treino", esquema="match-analysis.v1") == []

    # Período: `desde` inclusive, `ate` exclusive.
    assert listar(desde=mesmo.isoformat()) == todos[:2]
    assert listar(ate=mesmo.isoformat()) == todos[2:]
    assert listar(desde=mesmo.isoformat(), ate=mesmo.isoformat()) == []
    assert listar(desde=mesmo.isoformat(), esquema="training-analysis.v1") == []

    # Cursor: com `antes_id`, a página seguinte começa na outra luta do mesmo instante.
    [primeira] = listar(limite=1)
    seguinte = listar(antes=primeira["criada_em"], antes_id=primeira["analise_id"])
    assert seguinte == todos[1:]
    # Só com `antes`, o corte antigo pula a outra luta do mesmo instante (o achado do FF2).
    assert listar(antes=primeira["criada_em"]) == todos[2:]

    # Parâmetros inválidos: 422.
    for params in ({"esquema": "luta"}, {"tipo": "match-analysis.v1"}, {"desde": "ontem"}, {"antes_id": "x"}):
        r = k.client.get(f"{V1}/dojos/{dojo}/historico", params=params)
        assert r.status_code == 422 and _codigo(r) == "entrada-invalida", params
    # Os filtros não abrem outro dojo nem as análises de outra pessoa.
    de_b = cen.b.kendoca.client.get(f"{V1}/dojos/{dojo}/historico", params={"esquema": "match-analysis.v1"})
    assert _codigo(de_b) == "nao-encontrado"
    de_outra = cen.kendoca2.client.get(f"{V1}/dojos/{dojo}/historico", params={"desde": todos[2]["criada_em"]})
    assert de_outra.json() == []


def test_golpe_indeterminado(cen: Midia) -> None:
    """O golpe sem atacante determinado vira evento sem avaliação (S8). A cena 0 incompleta tem um de cada."""
    k, dojo = cen.a.kendoca, cen.a.id
    sessao = _sessao(k, dojo, "luta")
    pose = _pose(k, dojo, sessao, ndjson(quadros_luta(0, completa=False)))
    r = _pedir(k, dojo, sessao, {"pose_id": pose})
    assert r.status_code == 202, r.text
    assert _trabalhador(cen.mundo).executar_uma()
    analise = k.get(f"/dojos/{dojo}/tarefas/{r.json()['id']}").json()["analise_id"]
    eventos = k.get(f"/dojos/{dojo}/analises/{analise}/eventos").json()
    por_tipo = {e["tipo"]: e for e in eventos}
    assert len(eventos) == 2 and sorted(por_tipo) == ["golpe", "golpe_indeterminado"]
    indeterminado = por_tipo["golpe_indeterminado"]
    assert indeterminado["avaliacao"] is None and set(indeterminado["dados"]) == {"attacker_id", "reason"}
    assert por_tipo["golpe"]["avaliacao"]["veredito"] == "INVALIDO"
    assert mundo_sql_um(cen.mundo, "SELECT count(*) FROM app.avaliacao") == (1,)


def test_treino(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    trechos = [{"inicio_ms": 0, "fim_ms": 4000, "modalidade": "kihon"}]
    _, _, tarefa = _tarefa(cen, "treino", trechos_ms=trechos)
    assert _trabalhador(cen.mundo).executar_uma()
    feita = k.get(f"/dojos/{dojo}/tarefas/{tarefa}").json()
    assert feita["situacao"] == "concluida" and feita["perfil"] is None
    analise = k.get(f"/dojos/{dojo}/analises/{feita['analise_id']}").json()
    assert analise["esquema"] == "training-analysis.v1" and analise["perfil"] is None
    assert analise["documento"]["flags"] == ["sem_imagem"] and analise["documento"]["video"]["sha256"] is None
    assert k.get(f"/dojos/{dojo}/analises/{feita['analise_id']}/eventos").json() == []
    [item] = k.get(f"/dojos/{dojo}/historico").json()
    assert item["contagem"] is None and item["perfil"] is None
    # Só os números de cada kenshi, iguais aos do documento (F07-07a, FF3).
    kenshis = analise["documento"]["kenshis"]
    assert kenshis and len(item["treino"]) == len(kenshis)
    for nota, kenshi in zip(item["treino"], kenshis, strict=True):
        assert nota["kenshi_id"] == str(kenshi["kenshi_id"]) and nota["overall"] == kenshi["overall"]
        assert nota["pilares"] == {nome: p["score"] for nome, p in kenshi["pillars"].items()}
        assert set(nota) == {"kenshi_id", "overall", "pilares"}


def test_pedido_recusado(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    luta, treino = _sessao(k, dojo, "luta"), _sessao(k, dojo, "treino")
    pose_luta, pose_treino = _pose(k, dojo, luta), _pose(k, dojo, treino)
    casos = [
        (luta, {"pose_id": pose_luta}, None, "chave-idempotencia-ausente", 428),
        (luta, {"pose_id": pose_luta}, "chave com espaco", "entrada-invalida", 422),
        (luta, {"pose_id": pose_luta, "perfil": "outro"}, "k1", "perfil-nao-encontrado", 422),
        (luta, {"pose_id": pose_luta, "modalidade": "kihon"}, "k2", "parametros-invalidos", 422),
        (treino, {"pose_id": pose_treino, "perfil": "normal"}, "k3", "parametros-invalidos", 422),
        (treino, {"pose_id": pose_treino, "modalidade": "outra"}, "k4", "parametros-invalidos", 422),
        (
            treino,
            {"pose_id": pose_treino, "trechos_ms": [{"inicio_ms": 500, "fim_ms": 100, "modalidade": "kihon"}]},
            "k5",
            "parametros-invalidos",
            422,
        ),
        (luta, {"pose_id": pose_treino}, "k6", "nao-encontrado", 404),
        (luta, {"pose_id": str(uuid.uuid4())}, "k7", "nao-encontrado", 404),
    ]
    for sessao, corpo, chave, codigo, status in casos:
        r = _pedir(k, dojo, sessao, corpo, chave)
        assert (r.status_code, _codigo(r)) == (status, codigo), corpo
    assert mundo_sql_um(cen.mundo, "SELECT count(*) FROM app.tarefa") == (0,)


def test_fila_cheia_e_cancelamento(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao = _sessao(k, dojo, "luta")
    pose = _pose(k, dojo, sessao)
    tarefas = [_pedir(k, dojo, sessao, {"pose_id": pose, "perfil": p}, p).json()["id"] for p in ("normal", "rigido")]
    tarefas.append(_pedir(k, dojo, sessao, {"pose_id": pose, "perfil": "permissivo"}, "p").json()["id"])
    r = _pedir(k, dojo, sessao, {"pose_id": pose}, "quarta")
    assert (r.status_code, _codigo(r)) == (429, "fila-cheia")

    # Pendente: cancela na hora, e o trabalhador não a pega.
    r = k.post(f"/dojos/{dojo}/tarefas/{tarefas[0]}/cancelar")
    assert r.status_code == 200 and r.json()["situacao"] == "cancelada" and r.json()["concluida_em"]
    assert _codigo(k.post(f"/dojos/{dojo}/tarefas/{tarefas[0]}/cancelar")) == "tarefa-encerrada"
    assert _pedir(k, dojo, sessao, {"pose_id": pose}, "quarta").status_code == 202

    # Em execução: o pedido fica registrado e o trabalhador para no próximo lote. O relógio do teste é fixo, então
    # a ordem entre as pendentes não importa aqui.
    with cen.mundo.app.state.sessoes() as db:
        reserva = fila.reservar(db, cen.mundo.relogio())
    assert reserva is not None and str(reserva.tarefa_id) != tarefas[0]
    executando = str(reserva.tarefa_id)
    r = k.post(f"/dojos/{dojo}/tarefas/{executando}/cancelar")
    assert r.json()["situacao"] == "executando" and r.json()["cancelamento_pedido_em"]
    assert k.post(f"/dojos/{dojo}/tarefas/{executando}/cancelar").json() == r.json()
    with cen.mundo.app.state.sessoes() as db:
        fila.contexto.declarar_usuario(db, reserva.solicitante_id)
        fila.contexto.declarar_dojo(db, reserva.dojo_id)
        _trabalhador(cen.mundo)._executar(db, reserva)
    assert _situacao(cen.mundo, executando) == ("cancelada", None, 1)
    acoes = [a for a in _acoes(cen.mundo, dojo) if a.startswith("analise.cancel")]
    assert acoes == ["analise.cancelada", "analise.cancelamento_pedido", "analise.cancelada"]


def test_reserva_vencida(cen: Midia) -> None:
    mundo = cen.mundo
    _, _, tarefa = _tarefa(cen)
    for tentativa in (1, 2, 3):
        with mundo.app.state.sessoes() as db:
            assert fila.reservar(db, mundo.relogio()) is not None
        assert _situacao(mundo, tarefa) == ("executando", None, tentativa)
        mundo.relogio.agora += timedelta(minutes=2)
    # Terceira reserva vencida: as tentativas acabaram.
    assert _trabalhador(mundo).executar_uma() is False
    assert _situacao(mundo, tarefa) == ("falhou", "tentativas-esgotadas", 3)

    # Reserva vencida com cancelamento pedido: cancelada.
    _, _, outra = _tarefa(cen, chave="c2")
    with mundo.app.state.sessoes() as db:
        fila.reservar(db, mundo.relogio())
    cen.a.kendoca.post(f"/dojos/{cen.a.id}/tarefas/{outra}/cancelar")
    mundo.relogio.agora += timedelta(minutes=2)
    assert _trabalhador(mundo).executar_uma() is False
    assert _situacao(mundo, outra) == ("cancelada", None, 1)

    # Reserva vencida com tentativas sobrando: volta à fila e conclui.
    _, _, terceira = _tarefa(cen, chave="c3")
    with mundo.app.state.sessoes() as db:
        fila.reservar(db, mundo.relogio())
    mundo.relogio.agora += timedelta(minutes=2)
    assert _trabalhador(mundo).executar_uma() is True
    assert _situacao(mundo, terceira) == ("concluida", None, 2)


def test_falha_passageira(cen: Midia, monkeypatch: pytest.MonkeyPatch) -> None:
    mundo = cen.mundo
    _, _, tarefa = _tarefa(cen)

    def disco_fora(*_: Any) -> Any:
        raise OSError("sem disco")

    monkeypatch.setattr(fila, "_quadros", disco_fora)
    assert _trabalhador(mundo).executar_uma()
    assert _situacao(mundo, tarefa) == ("pendente", None, 1)
    # Espera de 30 s antes da segunda tentativa, 2 min antes da terceira.
    assert _trabalhador(mundo).executar_uma() is False
    for espera, tentativa in ((31, 2), (121, 3)):
        mundo.relogio.agora += timedelta(seconds=espera)
        assert _trabalhador(mundo).executar_uma()
    assert _situacao(mundo, tarefa) == ("falhou", "tentativas-esgotadas", 3)
    assert [fila.espera(t).total_seconds() for t in (1, 2, 3)] == [30, 120, 480]
    assert _acoes(mundo, cen.a.id).count("analise.falhou") == 1


def test_falhas_definitivas(cen: Midia, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    mundo = cen.mundo

    def rodar(chave: str) -> tuple[Any, ...]:
        _, pose, tarefa = _tarefa(cen, chave=chave)
        assert _trabalhador(mundo).executar_uma()
        situacao = _situacao(mundo, tarefa)
        mundo.sql(
            f"UPDATE app.tarefa SET situacao = 'cancelada', concluida_em = now(), erro = NULL WHERE id = '{tarefa}'"
        )
        return (pose, *situacao)

    # Keypoints que não conferem com o SHA-256 gravado.
    original = fila._quadros

    def sha_errado(armazenamento: Any, pose: Any) -> Any:
        pose.sha256 = "0" * 64
        return original(armazenamento, pose)

    monkeypatch.setattr(fila, "_quadros", sha_errado)
    assert rodar("a")[1:] == ("falhou", "keypoints-indisponiveis", 1)
    monkeypatch.setattr(fila, "_quadros", original)

    # Arquivo dos keypoints apagado.
    def sem_arquivo(*_: Any) -> Any:
        raise FileNotFoundError

    ler_quadros = motor.ler_quadros  # `fila.motor` é o próprio módulo `motor`: guardar antes de trocar
    monkeypatch.setattr(motor, "ler_quadros", sem_arquivo)
    assert rodar("b")[1:] == ("falhou", "keypoints-indisponiveis", 1)
    monkeypatch.setattr(motor, "ler_quadros", ler_quadros)

    # Pose que sumiu dos parâmetros.
    _, _, tarefa = _tarefa(cen, chave="c")
    mundo.sql(
        "UPDATE app.tarefa SET parametros = jsonb_set(parametros, '{pose_id}', to_jsonb(CAST(:p AS text))) "
        "WHERE id = :t",
        p=str(uuid.uuid4()),
        t=tarefa,
    )
    assert _trabalhador(mundo).executar_uma()
    assert _situacao(mundo, tarefa) == ("falhou", "keypoints-indisponiveis", 1)

    # Defeito: definitivo, e o log guarda só o tipo.
    def defeito(*_: Any, **__: Any) -> Any:
        raise RuntimeError("segredo")

    monkeypatch.setattr(motor, "analisar_luta", defeito)
    fila.configurar_log()
    capsys.readouterr()
    assert rodar("d")[1:] == ("falhou", "erro-interno", 1)
    log = capsys.readouterr().out
    assert '"excecao": "RuntimeError"' in log and "segredo" not in log

    # Tempo máximo de 30 min por tentativa.
    def demorada(quadros: Any, perfil: Any, *, controle: Any, **_: Any) -> Any:
        mundo.relogio.agora += timedelta(minutes=31)
        controle.raise_if_cancelled(10)

    monkeypatch.setattr(fila.motor, "analisar_luta", demorada)
    assert rodar("e")[1:] == ("falhou", "tempo-esgotado", 1)


def test_reserva_perdida(cen: Midia, monkeypatch: pytest.MonkeyPatch) -> None:
    mundo = cen.mundo
    analisar = motor.analisar_luta

    def outro_pegou(*args: Any, **kwargs: Any) -> Any:
        documento = analisar(*args, **{**kwargs, "controle": None})
        mundo.sql("UPDATE app.tarefa SET tentativas = tentativas + 1")
        return documento

    monkeypatch.setattr(fila.motor, "analisar_luta", outro_pegou)
    _, _, tarefa = _tarefa(cen)
    assert _trabalhador(mundo).executar_uma()
    # Nada foi gravado: a tarefa continua com o outro trabalhador.
    assert _situacao(mundo, tarefa) == ("executando", None, 2)
    assert mundo_sql_um(mundo, "SELECT count(*) FROM app.analise") == (0,)

    # Também na conclusão: a reserva some entre o último lote e a gravação.
    def some_no_fim(*args: Any, controle: Any, **kwargs: Any) -> Any:
        documento = analisar(*args, **kwargs)
        mundo.sql("UPDATE app.tarefa SET tentativas = tentativas + 1 WHERE id = :t", t=segunda)
        return documento

    monkeypatch.setattr(fila.motor, "analisar_luta", some_no_fim)
    _, _, segunda = _tarefa(cen, chave="c2")
    mundo.relogio.agora += timedelta(minutes=5)  # a reserva da primeira vence: ela volta à fila, atrás da segunda
    assert _trabalhador(mundo).executar_uma()
    assert mundo_sql_um(mundo, "SELECT count(*) FROM app.analise") == (0,)


def test_reserva_perdida_ao_falhar(cen: Midia, monkeypatch: pytest.MonkeyPatch) -> None:
    """A falha chega quando a tarefa já é de outro trabalhador: nada muda, nem a auditoria."""
    mundo = cen.mundo

    def falha_tardia(*_: Any, **__: Any) -> Any:
        mundo.sql("UPDATE app.tarefa SET tentativas = tentativas + 1")
        raise ErroAnalise("sem-praticantes")

    monkeypatch.setattr(motor, "analisar_luta", falha_tardia)
    _, _, tarefa = _tarefa(cen)
    assert _trabalhador(mundo).executar_uma()
    assert _situacao(mundo, tarefa) == ("executando", None, 2)
    assert "analise.falhou" not in _acoes(mundo, cen.a.id)


def test_reserva_perdida_na_gravacao(cen: Midia, monkeypatch: pytest.MonkeyPatch) -> None:
    mundo = cen.mundo
    controle_original = fila.Controle.raise_if_cancelled
    chamadas = {"n": 0}

    def ultimo_lote(self: fila.Controle, frames_read: int = 0) -> None:
        controle_original(self, frames_read)
        chamadas["n"] += 1
        if frames_read == 277:  # o controle depois da análise: outro trabalhador pega a tarefa antes da gravação
            mundo.sql("UPDATE app.tarefa SET tentativas = tentativas + 1")

    monkeypatch.setattr(fila.Controle, "raise_if_cancelled", ultimo_lote)
    _, _, tarefa = _tarefa(cen)
    assert _trabalhador(mundo).executar_uma()
    assert _situacao(mundo, tarefa) == ("executando", None, 2)
    assert mundo_sql_um(mundo, "SELECT count(*) FROM app.analise") == (0,)
    assert chamadas["n"] > 1


def test_falha_no_banco_ao_repetir(cen: Midia, monkeypatch: pytest.MonkeyPatch) -> None:
    """A tarefa já não é deste trabalhador quando a falha passageira é tratada: nada muda."""
    mundo = cen.mundo
    _, _, tarefa = _tarefa(cen)

    def falha(*_: Any) -> Any:
        mundo.sql("UPDATE app.tarefa SET tentativas = tentativas + 1")
        raise OperationalError("x", {}, Exception())

    monkeypatch.setattr(fila, "_quadros", falha)
    assert _trabalhador(mundo).executar_uma()
    assert _situacao(mundo, tarefa) == ("executando", None, 2)


def test_rodar(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    fila.configurar_log()
    fila.configurar_log()
    trabalhador = fila.Trabalhador(None, None, lambda: None)  # type: ignore[arg-type]
    parar = fila.threading.Event()
    passos = iter(["banco", True, False])

    def executar_uma() -> bool:
        passo = next(passos)
        if passo == "banco":
            raise OperationalError("x", {}, Exception())
        if passo is False:
            parar.set()
        return bool(passo)

    monkeypatch.setattr(trabalhador, "executar_uma", executar_uma)
    trabalhador.rodar(parar, intervalo=0)
    assert '"evento": "fila-indisponivel", "excecao": "OperationalError"' in capsys.readouterr().out


# --- Permissões e isolamento (S9) -------------------------------------------------------------------------------


def test_permissoes(cen: Midia) -> None:
    k, dojo, b = cen.a.kendoca, cen.a.id, cen.b.id
    sessao, pose, tarefa = _tarefa(cen)
    assert _trabalhador(cen.mundo).executar_uma()
    analise = k.get(f"/dojos/{dojo}/tarefas/{tarefa}").json()["analise_id"]
    leituras = [
        f"/dojos/{dojo}/tarefas/{tarefa}",
        f"/dojos/{dojo}/analises/{analise}",
        f"/dojos/{dojo}/analises/{analise}/eventos",
    ]
    # No próprio dojo, sem ser o dono: 403.
    for pessoa in (cen.a.professor, cen.a.gestor, cen.kendoca2):
        for caminho in leituras:
            assert _codigo(pessoa.get(caminho)) == "sem-permissao", caminho
        assert _codigo(pessoa.post(f"/dojos/{dojo}/tarefas/{tarefa}/cancelar")) == "sem-permissao"
        assert pessoa.get(f"/dojos/{dojo}/historico").json() == []
        assert pessoa.get(f"/dojos/{dojo}/sessoes").json() == []
    assert _codigo(_pedir(cen.a.professor, dojo, sessao, {"pose_id": pose})) == "sem-permissao"
    assert _codigo(_pedir(cen.kendoca2, dojo, sessao, {"pose_id": pose}, "x")) == "sem-permissao"
    # Outro dojo, sem vínculo ou administrador: 404.
    for pessoa in (cen.b.kendoca, cen.b.gestor, cen.admin, cen.fora):
        for caminho in [*leituras, f"/dojos/{dojo}/historico", f"/dojos/{dojo}/sessoes"]:
            assert _codigo(pessoa.get(caminho)) == "nao-encontrado", caminho
    # IDs de A pelo caminho de B.
    for caminho in leituras:
        assert _codigo(cen.b.kendoca.get(caminho.replace(dojo, b))) == "nao-encontrado", caminho
    assert _codigo(_pedir(cen.b.kendoca, b, sessao, {"pose_id": pose})) == "nao-encontrado"
    # A chave é de cada pessoa: a mesma chave, por outra pessoa, é outro pedido.
    sessao_b = _sessao(cen.b.kendoca, b, "luta")
    pose_b = _pose(cen.b.kendoca, b, sessao_b)
    assert _pedir(cen.b.kendoca, b, sessao_b, {"pose_id": pose_b}, "c1").status_code == 202
    assert mundo_sql_um(cen.mundo, "SELECT count(*) FROM app.auditoria WHERE acao = 'acesso.negado'")[0] > 0


def test_mesma_chave_noutro_dojo(cen: Midia) -> None:
    """Um kendoca que trocou de dojo não reaproveita a chave de uma tarefa que o RLS agora esconde."""
    _tarefa(cen)
    k = cen.a.kendoca
    cen.a.gestor.delete(f"/dojos/{cen.a.id}/vinculos/{cen.a.vinculos['kendoca']}")
    cen.mundo.convidar(cen.b.gestor, cen.b.id, k, "kendoca")
    sessao = _sessao(k, cen.b.id, "luta")
    pose = _pose(k, cen.b.id, sessao)
    assert _codigo(_pedir(k, cen.b.id, sessao, {"pose_id": pose})) == "idempotencia-conflito"


def test_nao_ha_tarefa_de_outro_dojo_no_trabalhador(cen: Midia) -> None:
    """O trabalhador lê com o contexto do dojo da tarefa: a pose de outro dojo não aparece."""
    _, _, tarefa = _tarefa(cen)
    sessao_b = _sessao(cen.b.kendoca, cen.b.id, "luta")
    pose_b = _pose(cen.b.kendoca, cen.b.id, sessao_b)
    cen.mundo.sql(
        "UPDATE app.tarefa SET parametros = jsonb_set(parametros, '{pose_id}', to_jsonb(CAST(:p AS text))) "
        "WHERE id = :t",
        p=pose_b,
        t=tarefa,
    )
    assert _trabalhador(cen.mundo).executar_uma()
    assert _situacao(cen.mundo, tarefa) == ("falhou", "keypoints-indisponiveis", 1)


def test_listar_sessoes(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessoes = []
    for _ in range(3):
        sessoes.append(_sessao(k, dojo))
        cen.mundo.relogio.agora += timedelta(seconds=1)
    _sessao(cen.kendoca2, dojo)
    cen.mundo.sql("UPDATE app.sessao_analise SET criado_em = now() - (random() * interval '1 day')")
    lista = k.get(f"/dojos/{dojo}/sessoes").json()
    assert sorted(s["id"] for s in lista) == sorted(sessoes)
    datas = [s["criado_em"] for s in lista]
    assert datas == sorted(datas, reverse=True)
    [primeira] = k.get(f"/dojos/{dojo}/sessoes?limite=1").json()
    resto = k.client.get(f"{V1}/dojos/{dojo}/sessoes", params={"antes": primeira["criado_em"]}).json()
    assert [primeira, *resto] == lista
    assert _codigo(k.get(f"/dojos/{dojo}/sessoes?limite=0")) == "entrada-invalida"
