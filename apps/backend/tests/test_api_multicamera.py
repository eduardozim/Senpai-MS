"""Sessão com vários vídeos (F08-03, #211; decisões D1 a D3, com D1 e D3 revistas em #213), contra o PostgreSQL.

- **Limite (D1):** a sessão aceita até 4 vídeos, na luta e no treino (como na EE11). O vídeo expirado não conta; o
  descartado conta. Um vídeo a mais responde 409 `limite-videos`.
- **Sincronia (II4):** cada vídeo tem o seu deslocamento em ms, entre −600.000 e 600.000, e a data da gravação, se o
  navegador a leu do arquivo. Só o titular muda o deslocamento, com auditoria.
- **Análise por vídeo:** cada vídeo tem os seus keypoints e a sua análise; Aka e Shiro se corrigem por análise (D2).
- **Painel (D3):** com `sem_substituidas`, o histórico deixa de fora as análises de sessões com análises de 2 ou mais
  vídeos diferentes. O ângulo sem análise (EE11) e a correção de Aka e Shiro do mesmo vídeo não contam.

O cenário é o dos testes de análises (`test_api_analises.py`): dois dojos, A e B, e um segundo kendoca em A.
"""

from __future__ import annotations

import hashlib
from typing import Any

import pytest
import test_api_analises
from poses_sinteticas import mp4
from test_api_analises import _pedir, _pose, _trabalhador
from test_api_compartilhamento import _conceder
from test_api_dojos import V1, Pessoa, _codigo
from test_api_midia import Midia, _acoes, _declarar, _enviar, _sessao, consentir
from test_api_resultado import _analisada, _corrigir

from senpai_backend.privacidade.termos import VERSAO

pytestmark = pytest.mark.postgres

mundo = test_api_analises.mundo
cen = test_api_analises.cen


def _corpo(dados: bytes, **extra: Any) -> dict[str, Any]:
    return {
        "sha256": hashlib.sha256(dados).hexdigest(),
        "tamanho_bytes": len(dados),
        "tipo_midia": "video/mp4",
        "largura": 640,
        "altura": 480,
        "fps": 30,
        "declaracao_terceiros": VERSAO,
    } | extra


def _novo(pessoa: Pessoa, dojo: str, sessao: str, **extra: Any) -> Any:
    consentir(pessoa, dojo)
    return pessoa.post(f"/dojos/{dojo}/sessoes/{sessao}/videos", _corpo(mp4(2_000), **extra))


def _deslocar(pessoa: Pessoa, dojo: str, video: str, valor: Any) -> Any:
    return pessoa.patch(f"/dojos/{dojo}/videos/{video}", {"deslocamento_ms": valor})


def _painel(pessoa: Pessoa, dojo: str) -> list[str]:
    r = pessoa.client.get(f"{V1}/dojos/{dojo}/historico", params={"sem_substituidas": "true"})
    assert r.status_code == 200, r.text
    return [h["analise_id"] for h in r.json()]


# --- Limite de vídeos (D1) ---------------------------------------------------------------------------------------


def test_luta_aceita_quatro_videos(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao = _sessao(k, dojo, "luta")
    for _ in range(4):
        assert _novo(k, dojo, sessao).status_code == 201
    r = _novo(k, dojo, sessao)
    assert r.status_code == 409 and _codigo(r) == "limite-videos"
    assert len(k.get(f"/dojos/{dojo}/sessoes/{sessao}").json()["videos"]) == 4
    # A recusa não grava vídeo nem auditoria de criação.
    assert _acoes(cen.mundo, dojo).count("video.criado") == 4


def test_treino_aceita_quatro_videos(cen: Midia) -> None:
    """Os outros ângulos do treino são só para ver (EE11); o limite é o mesmo da luta (#213)."""
    k, dojo = cen.a.kendoca, cen.a.id
    sessao = _sessao(k, dojo, "treino")
    for _ in range(4):
        assert _novo(k, dojo, sessao).status_code == 201
    r = _novo(k, dojo, sessao)
    assert r.status_code == 409 and _codigo(r) == "limite-videos"


def test_expirado_nao_conta_e_descartado_conta(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao = _sessao(k, dojo, "treino")
    ids = [_novo(k, dojo, sessao).json()["video"]["id"] for _ in range(4)]
    cen.mundo.sql("UPDATE app.video SET situacao = 'expirado' WHERE id = :v", v=ids[0])
    quinto = _novo(k, dojo, sessao)
    assert quinto.status_code == 201, quinto.text
    # O descartado continua contando: pode já ter keypoints e análise.
    assert k.delete(f"/dojos/{dojo}/videos/{ids[1]}").status_code == 204
    r = _novo(k, dojo, sessao)
    assert r.status_code == 409 and _codigo(r) == "limite-videos"


def test_limite_por_sessao(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    uma, outra = _sessao(k, dojo, "treino"), _sessao(k, dojo, "treino")
    for _ in range(4):
        assert _novo(k, dojo, uma).status_code == 201
    assert _novo(k, dojo, outra).status_code == 201


# --- Deslocamento e data da gravação (II4) -----------------------------------------------------------------------


def test_deslocamento_e_gravacao_na_criacao(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao = _sessao(k, dojo, "luta")
    padrao = _novo(k, dojo, sessao).json()["video"]
    assert (padrao["deslocamento_ms"], padrao["gravado_em"]) == (0.0, None)
    nulo = _novo(k, dojo, sessao, deslocamento_ms=None, gravado_em=None).json()["video"]
    assert (nulo["deslocamento_ms"], nulo["gravado_em"]) == (0.0, None)
    r = _novo(k, dojo, sessao, deslocamento_ms="-1234.567", gravado_em="2026-12-20T10:15:30.250-03:00")
    assert r.status_code == 201, r.text
    video = r.json()["video"]
    assert video["deslocamento_ms"] == -1234.567
    [visto] = [v for v in k.get(f"/dojos/{dojo}/sessoes/{sessao}").json()["videos"] if v["id"] == video["id"]]
    assert visto["deslocamento_ms"] == -1234.567
    assert visto["gravado_em"].startswith("2026-12-20T13:15:30.25")


@pytest.mark.parametrize("valor", [-600_000, 600_000, 0.001])
def test_deslocamento_nos_limites(cen: Midia, valor: float) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao = _sessao(k, dojo, "luta")
    assert _novo(k, dojo, sessao, deslocamento_ms=valor).status_code == 201
    video = _novo(k, dojo, sessao).json()["video"]["id"]
    r = _deslocar(k, dojo, video, valor)
    assert r.status_code == 200, r.text
    assert r.json()["deslocamento_ms"] == valor


@pytest.mark.parametrize("valor", [-600_000.001, 600_001, 0.0001, None, "x"])
def test_deslocamento_fora_dos_limites(cen: Midia, valor: Any) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao = _sessao(k, dojo, "luta")
    if valor is not None:
        r = _novo(k, dojo, sessao, deslocamento_ms=valor)
        assert r.status_code == 422 and _codigo(r) == "entrada-invalida"
    video = _novo(k, dojo, sessao).json()["video"]["id"]
    r = _deslocar(k, dojo, video, valor)
    assert r.status_code == 422 and _codigo(r) == "entrada-invalida"


def test_so_o_titular_muda_o_deslocamento(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao = _sessao(k, dojo, "luta")
    video = _novo(k, dojo, sessao).json()["video"]["id"]
    assert _conceder(k, dojo, cen.a.professor, videos=True).status_code == 201
    for pessoa in (cen.a.professor, cen.kendoca2, cen.a.gestor):
        r = _deslocar(pessoa, dojo, video, 100)
        assert r.status_code == 403 and _codigo(r) == "sem-permissao", pessoa
    for pessoa in (cen.b.kendoca, cen.fora, cen.admin):
        r = _deslocar(pessoa, dojo, video, 100)
        assert r.status_code == 404 and _codigo(r) == "nao-encontrado", pessoa
    assert _deslocar(k, dojo, video, 250.5).json()["deslocamento_ms"] == 250.5
    # O professor com o compartilhamento vê o deslocamento, sem poder mudá-lo.
    [visto] = cen.a.professor.get(f"/dojos/{dojo}/sessoes/{sessao}").json()["videos"]
    assert visto["deslocamento_ms"] == 250.5
    assert "video.deslocamento_alterado" in _acoes(cen.mundo, dojo)


def test_deslocamento_de_video_expirado_ou_descartado(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao = _sessao(k, dojo, "luta")
    expirado = _novo(k, dojo, sessao).json()["video"]["id"]
    cen.mundo.sql("UPDATE app.video SET situacao = 'expirado' WHERE id = :v", v=expirado)
    r = _deslocar(k, dojo, expirado, 10)
    assert r.status_code == 409 and _codigo(r) == "video-indisponivel"
    # O descartado pode ter análise, e a fusão ainda precisa do deslocamento dele.
    descartado = _novo(k, dojo, sessao).json()["video"]["id"]
    assert k.delete(f"/dojos/{dojo}/videos/{descartado}").status_code == 204
    assert _deslocar(k, dojo, descartado, 10).status_code == 200


def test_deslocamento_no_banco(cen: Midia) -> None:
    """O banco recusa o deslocamento fora do limite, mesmo sem passar pela API."""
    k, dojo = cen.a.kendoca, cen.a.id
    video = _novo(k, dojo, _sessao(k, dojo, "luta")).json()["video"]["id"]
    with pytest.raises(Exception, match="ck_video_deslocamento"):
        cen.mundo.sql("UPDATE app.video SET deslocamento_ms = 600001 WHERE id = :v", v=video)


# --- Análise por vídeo e painel (D2 e D3) ------------------------------------------------------------------------


def _video_pronto(pessoa: Pessoa, dojo: str, sessao: str) -> str:
    """Vídeo enviado e concluído, com as dimensões das cenas sintéticas de luta."""
    dados = mp4(2_000)
    envio = _declarar(pessoa, dojo, sessao, dados, largura=320, altura=180)
    assert _enviar(pessoa, envio["envio"]["url"], dados).status_code == 204
    video: str = envio["video"]["id"]
    assert pessoa.post(f"/dojos/{dojo}/videos/{video}/concluir").status_code == 200
    return video


def _analise_do_video(cen: Midia, sessao: str, video: str, chave: str) -> str:
    k, dojo = cen.a.kendoca, cen.a.id
    pose = _pose(k, dojo, sessao, video=video)
    r = _pedir(k, dojo, sessao, {"pose_id": pose}, chave)
    assert r.status_code == 202, r.text
    assert _trabalhador(cen.mundo).executar_uma()
    tarefa = k.get(f"/dojos/{dojo}/tarefas/{r.json()['id']}").json()
    assert tarefa["situacao"] == "concluida", tarefa
    analise: str = tarefa["analise_id"]
    return analise


def test_quatro_videos_com_analise_e_painel(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    _, _, simples = _analisada(cen, chave="simples")
    sessao = _sessao(k, dojo, "luta")
    videos = [_video_pronto(k, dojo, sessao) for _ in range(4)]
    analises = [_analise_do_video(cen, sessao, v, f"cam{i}") for i, v in enumerate(videos)]
    for video, analise in zip(videos, analises, strict=True):
        assert k.get(f"/dojos/{dojo}/analises/{analise}").json()["video_id"] == video
    # O histórico completo traz as quatro; o painel só a luta de uma câmera.
    todas = {h["analise_id"] for h in k.get(f"/dojos/{dojo}/historico").json()}
    assert todas == {simples, *analises}
    assert _painel(k, dojo) == [simples]


def test_painel_conta_so_videos_com_analise(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao = _sessao(k, dojo, "luta")
    primeiro = _video_pronto(k, dojo, sessao)
    analise = _analise_do_video(cen, sessao, primeiro, "cam0")
    # Ângulos sem análise (EE11), enviados, pendentes ou descartados, não tiram a luta do painel (#213).
    _video_pronto(k, dojo, sessao)
    pendente = _declarar(k, dojo, sessao, mp4(2_000))["video"]["id"]
    assert k.delete(f"/dojos/{dojo}/videos/{pendente}").status_code == 204
    assert _painel(k, dojo) == [analise]
    # Com a análise de um segundo vídeo, a luta sai até a análise fundida (F08-05; ver test_api_fusao).
    segundo = _video_pronto(k, dojo, sessao)
    _analise_do_video(cen, sessao, segundo, "cam1")
    assert _painel(k, dojo) == []
    # Descartar o vídeo não apaga a análise dele: a luta continua fora.
    assert k.delete(f"/dojos/{dojo}/videos/{segundo}").status_code == 204
    assert _painel(k, dojo) == []


def test_correcao_nao_conta_como_segundo_video(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao = _sessao(k, dojo, "luta")
    original = _analise_do_video(cen, sessao, _video_pronto(k, dojo, sessao), "cam0")
    r = _corrigir(k, dojo, original)
    assert r.status_code == 202, r.text
    assert _trabalhador(cen.mundo).executar_uma()
    corrigida = k.get(f"/dojos/{dojo}/tarefas/{r.json()['id']}").json()["analise_id"]
    assert _painel(k, dojo) == [corrigida]


# --- Análises no detalhe da sessão (F08-04b, #217; A3) ------------------------------------------------------------


def test_detalhe_da_sessao_lista_as_analises(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao = _sessao(k, dojo, "luta")
    assert k.get(f"/dojos/{dojo}/sessoes/{sessao}").json()["analises"] == []
    primeiro, segundo = _video_pronto(k, dojo, sessao), _video_pronto(k, dojo, sessao)
    a1 = _analise_do_video(cen, sessao, primeiro, "cam0")
    a2 = _analise_do_video(cen, sessao, segundo, "cam1")
    r = _corrigir(k, dojo, a2)
    assert r.status_code == 202, r.text
    assert _trabalhador(cen.mundo).executar_uma()
    a2c = k.get(f"/dojos/{dojo}/tarefas/{r.json()['id']}").json()["analise_id"]
    detalhe = k.get(f"/dojos/{dojo}/sessoes/{sessao}").json()
    resumo = [
        (a["id"], a["video_id"], a["substitui_id"], a["lados_invertidos"], a["esquema"]) for a in detalhe["analises"]
    ]
    assert resumo == [
        (a1, primeiro, None, False, "match-analysis.v1"),
        (a2, segundo, None, False, "match-analysis.v1"),
        (a2c, segundo, a2, True, "match-analysis.v1"),
    ]
    poses = {p["id"]: p["video_id"] for p in detalhe["poses"]}
    assert all(poses[a["pose_id"]] == a["video_id"] for a in detalhe["analises"])
    # Quem tem o compartilhamento vê a mesma lista; sem ele, o professor é negado.
    r = cen.a.professor.get(f"/dojos/{dojo}/sessoes/{sessao}")
    assert r.status_code == 403 and _codigo(r) == "sem-permissao"
    assert _conceder(k, dojo, cen.a.professor).status_code == 201
    assert cen.a.professor.get(f"/dojos/{dojo}/sessoes/{sessao}").json()["analises"] == detalhe["analises"]
    r = cen.kendoca2.get(f"/dojos/{dojo}/sessoes/{sessao}")
    assert r.status_code == 403 and _codigo(r) == "sem-permissao"
