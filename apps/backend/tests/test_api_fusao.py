"""Análise fundida dos ângulos da luta (F08-05a, #219; decisões F1 a F7), contra o PostgreSQL.

- **Pedido (F2):** só o titular, com `Idempotency-Key`; exige uma sessão de luta com 2 ou mais vídeos com análise
  vigente (A3). Pedir de novo cria uma análise nova que aponta a fundida anterior.
- **Retrato (F3):** a tarefa guarda a análise, a pose, o deslocamento e a troca de lados de cada vídeo no momento do
  pedido; mudar o deslocamento depois não muda a fusão pedida.
- **Execução:** o trabalhador analisa cada ângulo de novo e funde os golpes; a análise fundida não tem vídeo nem pose
  próprios e não grava eventos (F6).
- **Histórico e painel (F08-05b, #221; R4):** o histórico lista a fundida; no painel, a luta de vários ângulos conta
  uma vez, pela fundida vigente, e as análises de cada ângulo ficam fora.

Os ângulos são a mesma luta sintética (`test_api_analises.LUTA`): cada golpe aparece uma vez na fusão.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
import senpai_schemas
import test_api_analises
from test_api_analises import _situacao, _trabalhador
from test_api_compartilhamento import _conceder
from test_api_dojos import V1, Pessoa, _codigo
from test_api_midia import Midia, _acoes, _sessao
from test_api_multicamera import _analise_do_video, _deslocar, _painel, _video_pronto
from test_api_resultado import _corrigir

pytestmark = pytest.mark.postgres

mundo = test_api_analises.mundo
cen = test_api_analises.cen


def _fundir(pessoa: Pessoa, dojo: str, sessao: str, chave: str | None = "fusao-1", **corpo: Any) -> Any:
    headers = {} if chave is None else {"Idempotency-Key": chave}
    return pessoa.client.post(f"{V1}/dojos/{dojo}/sessoes/{sessao}/analise-fundida", json=corpo, headers=headers)


def _luta_com_angulos(cen: Midia, n: int = 2) -> tuple[str, list[str], list[str]]:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao = _sessao(k, dojo, "luta")
    videos = [_video_pronto(k, dojo, sessao) for _ in range(n)]
    analises = [_analise_do_video(cen, sessao, v, f"cam{i}") for i, v in enumerate(videos)]
    return sessao, videos, analises


def _executar(cen: Midia, tarefa: str) -> dict[str, Any]:
    assert _trabalhador(cen.mundo).executar_uma()
    resultado: dict[str, Any] = cen.a.kendoca.get(f"/dojos/{cen.a.id}/tarefas/{tarefa}").json()
    return resultado


def test_fusao_de_dois_angulos(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao, videos, analises = _luta_com_angulos(cen)
    assert _deslocar(k, dojo, videos[1], 0).status_code == 200

    r = _fundir(k, dojo, sessao)
    assert r.status_code == 202, r.text
    tarefa = r.json()
    assert tarefa["pose_id"] is None and tarefa["perfil"] == "normal" and tarefa["situacao"] == "pendente"
    quadros = [k.get(f"/dojos/{dojo}/analises/{a}").json()["documento"]["tracking"]["frames"] for a in analises]
    assert tarefa["total"] == sum(quadros)
    # O mesmo pedido com a mesma chave devolve a mesma tarefa.
    repetido = _fundir(k, dojo, sessao)
    assert repetido.status_code == 200 and repetido.json()["id"] == tarefa["id"]

    concluida = _executar(cen, tarefa["id"])
    assert concluida["situacao"] == "concluida" and concluida["progresso"] == sum(quadros)
    fundida = k.get(f"/dojos/{dojo}/analises/{concluida['analise_id']}").json()
    assert fundida["esquema"] == "fused-match-analysis.v1"
    assert fundida["video_id"] is None and fundida["pose_id"] is None and fundida["substitui_id"] is None
    assert fundida["perfil"]["nome"] == "normal" and fundida["lados_invertidos"] is False
    doc = fundida["documento"]
    senpai_schemas.validate(doc)
    assert doc["flags"] == ["sem_imagem"]
    assert [(c["camera_id"], c["analysis_id"], c["label"], c["sides_swapped"]) for c in doc["cameras"]] == [
        (videos[0], analises[0], "1", False),
        (videos[1], analises[1], "2", False),
    ]
    um = k.get(f"/dojos/{dojo}/analises/{analises[0]}").json()["documento"]
    assert len(doc["strikes"]) == len(um["strikes"]) + len(um["undetermined"]) > 0
    assert all(s["num_cameras"] == 2 and len(s["absorbed"]) == 1 for s in doc["strikes"])
    # Sem eventos nesta etapa (F6).
    assert k.get(f"/dojos/{dojo}/analises/{fundida['id']}/eventos").json() == []
    assert "analise.fusao_solicitada" in _acoes(cen.mundo, dojo)

    # O detalhe da sessão lista a fundida, sem vídeo.
    detalhe = k.get(f"/dojos/{dojo}/sessoes/{sessao}").json()
    assert (detalhe["analises"][-1]["id"], detalhe["analises"][-1]["video_id"]) == (fundida["id"], None)
    # O histórico traz a fundida e as dos ângulos; o painel, só a fundida (R4).
    historico = {h["analise_id"]: h for h in k.get(f"/dojos/{dojo}/historico").json()}
    assert set(historico) == {fundida["id"], *analises}
    item = historico[fundida["id"]]
    assert item["esquema"] == "fused-match-analysis.v1" and item["contagem"] == doc["counts"]
    assert item["avisos"] == ["sem_imagem"] and item["treino"] is None and item["perfil"]["nome"] == "normal"
    assert item["angulos"] == 2 and historico[analises[0]]["angulos"] is None
    por_lado = item["contagem_por_lado"]
    assert sum(sum(lado.values()) for lado in por_lado.values()) == len(doc["strikes"])
    assert por_lado["AKA"]["INDETERMINADO"] == por_lado["SHIRO"]["INDETERMINADO"] == 0
    assert _painel(k, dojo) == [fundida["id"]]
    luta = k.client.get(f"{V1}/dojos/{dojo}/historico", params={"tipo": "luta"}).json()
    assert {h["analise_id"] for h in luta} == set(historico)
    assert k.client.get(f"{V1}/dojos/{dojo}/historico", params={"tipo": "treino"}).json() == []

    # Pedir de novo cria outra análise, que aponta a anterior; nada é sobrescrito.
    r = _fundir(k, dojo, sessao, chave="fusao-2")
    assert r.status_code == 202, r.text
    nova = _executar(cen, r.json()["id"])["analise_id"]
    assert k.get(f"/dojos/{dojo}/analises/{nova}").json()["substitui_id"] == fundida["id"]
    assert k.get(f"/dojos/{dojo}/analises/{fundida['id']}").json()["documento"] == doc
    # A terceira aponta a segunda, a fundida vigente.
    r = _fundir(k, dojo, sessao, chave="fusao-3")
    terceira = _executar(cen, r.json()["id"])["analise_id"]
    assert k.get(f"/dojos/{dojo}/analises/{terceira}").json()["substitui_id"] == nova
    # No painel, só a fundida vigente: as substituídas ficam fora, a luta conta uma vez.
    assert _painel(k, dojo) == [terceira]


def test_retrato_do_pedido_e_analise_vigente(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao, videos, analises = _luta_com_angulos(cen)
    # A correção de Aka e Shiro do segundo vídeo passa a ser a análise vigente dele (A3).
    r = _corrigir(k, dojo, analises[1])
    assert r.status_code == 202, r.text
    corrigida = _executar(cen, r.json()["id"])["analise_id"]
    assert _deslocar(k, dojo, videos[1], 1500).status_code == 200

    r = _fundir(k, dojo, sessao, perfil="rigido")
    assert r.status_code == 202, r.text
    # O deslocamento mudado depois do pedido não entra na fusão (F3).
    assert _deslocar(k, dojo, videos[1], -2500).status_code == 200
    concluida = _executar(cen, r.json()["id"])
    doc = k.get(f"/dojos/{dojo}/analises/{concluida['analise_id']}").json()["documento"]
    assert [(c["analysis_id"], c["offset_ms"], c["sides_swapped"]) for c in doc["cameras"]] == [
        (analises[0], 0.0, False),
        (corrigida, 1500.0, True),
    ]
    assert doc["fusion"]["profile_name"] == "rigido" and doc["profile"]["key"] == "rigido"


def test_quatro_angulos(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao, videos, _ = _luta_com_angulos(cen, 4)
    r = _fundir(k, dojo, sessao)
    assert r.status_code == 202, r.text
    doc = k.get(f"/dojos/{dojo}/analises/{_executar(cen, r.json()['id'])['analise_id']}").json()["documento"]
    assert [c["camera_id"] for c in doc["cameras"]] == videos
    # Quórum do legado com 4 câmeras no perfil normal: ceil(4 × 0,6) = 3.
    assert {s["required_quorum"] for s in doc["strikes"]} == {3}


def test_recusas(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    # Treino.
    treino = _sessao(k, dojo, "treino")
    r = _fundir(k, dojo, treino)
    assert r.status_code == 409 and _codigo(r) == "sessao-nao-e-luta"
    # Luta com um ângulo analisado e outro sem análise (EE11).
    sessao = _sessao(k, dojo, "luta")
    _analise_do_video(cen, sessao, _video_pronto(k, dojo, sessao), "recusa0")
    _video_pronto(k, dojo, sessao)
    r = _fundir(k, dojo, sessao, chave="fusao-b")
    assert r.status_code == 409 and _codigo(r) == "angulos-insuficientes"
    # A correção do mesmo vídeo não conta como outro ângulo.
    sem_ang = _sessao(k, dojo, "luta")
    original = _analise_do_video(cen, sem_ang, _video_pronto(k, dojo, sem_ang), "cam9")
    assert _corrigir(k, dojo, original, chave="corr-9").status_code == 202
    assert _trabalhador(cen.mundo).executar_uma()
    r = _fundir(k, dojo, sem_ang, chave="fusao-c")
    assert r.status_code == 409 and _codigo(r) == "angulos-insuficientes"
    # Sem chave, perfil sem versão aprovada e chave repetida com outro pedido.
    luta, _, _ = _luta_com_angulos(cen)
    r = _fundir(k, dojo, luta, chave=None)
    assert r.status_code == 428 and _codigo(r) == "chave-idempotencia-ausente"
    r = _fundir(k, dojo, luta, chave="fusao-d", perfil="nenhum")
    assert r.status_code == 422 and _codigo(r) == "perfil-nao-encontrado"
    assert _fundir(k, dojo, luta, chave="fusao-e").status_code == 202
    r = _fundir(k, dojo, luta, chave="fusao-e", perfil="rigido")
    assert r.status_code == 409 and _codigo(r) == "idempotencia-conflito"
    r = _fundir(k, dojo, luta, chave="fusao-f", perfil="Normal")
    assert r.status_code == 422 and _codigo(r) == "entrada-invalida"


def test_permissoes(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao, _, _ = _luta_com_angulos(cen)
    # O professor, mesmo com o compartilhamento, só lê; o outro kendoca é negado; outro dojo não aparece.
    assert _conceder(k, dojo, cen.a.professor).status_code == 201
    r = _fundir(cen.a.professor, dojo, sessao)
    assert r.status_code == 403 and _codigo(r) == "sem-permissao"
    r = _fundir(cen.kendoca2, dojo, sessao)
    assert r.status_code == 403 and _codigo(r) == "sem-permissao"
    r = _fundir(k, dojo, str(uuid.uuid4()))
    assert r.status_code == 404 and _codigo(r) == "nao-encontrado"
    r = _fundir(cen.b.kendoca, cen.b.id, sessao)
    assert r.status_code == 404 and _codigo(r) == "nao-encontrado"
    # Quem tem o compartilhamento lê a análise fundida.
    r = _fundir(k, dojo, sessao)
    analise = _executar(cen, r.json()["id"])["analise_id"]
    assert cen.a.professor.get(f"/dojos/{dojo}/analises/{analise}").json()["esquema"] == "fused-match-analysis.v1"


def test_keypoints_que_sumiram(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao, _, _ = _luta_com_angulos(cen)
    tarefa = _fundir(k, dojo, sessao).json()["id"]
    cen.mundo.sql(
        "UPDATE app.tarefa SET parametros = jsonb_set(parametros, '{fontes,1,pose_id}', to_jsonb(CAST(:p AS text))) "
        "WHERE id = :t",
        p=str(uuid.uuid4()),
        t=tarefa,
    )
    assert _trabalhador(cen.mundo).executar_uma()
    assert _situacao(cen.mundo, tarefa) == ("falhou", "keypoints-indisponiveis", 1)
