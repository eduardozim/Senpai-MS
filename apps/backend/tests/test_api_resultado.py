"""Complementos da tela de resultado (F07-06a, #150; decisões EE2 e EE3), contra o PostgreSQL.

- **Keypoints por URL:** o titular e quem tem o compartilhamento com o escopo `videos` (resposta 2a) recebem a URL
  de leitura dos keypoints guardados, que entrega o NDJSON com gzip.
- **Correção de Aka e Shiro:** o titular pede uma análise nova da mesma luta, com os lados trocados depois do
  rastreamento; a original fica como está, e corrigir de novo desfaz a troca.

O cenário é o dos testes de análises (`test_api_analises.py`): dois dojos, A e B, e um segundo kendoca em A.
"""

from __future__ import annotations

from typing import Any

import pytest
import test_api_analises
from analises_sinteticas import ndjson, quadros_luta
from test_api_analises import LUTA, _pedir, _pose, _tarefa, _trabalhador
from test_api_compartilhamento import _conceder
from test_api_dojos import V1, Pessoa, _codigo
from test_api_midia import Midia, _acoes, _sessao

pytestmark = pytest.mark.postgres

mundo = test_api_analises.mundo
cen = test_api_analises.cen

OUTRO = {"AKA": "SHIRO", "SHIRO": "AKA", "KENSHI_AKA": "KENSHI_SHIRO", "KENSHI_SHIRO": "KENSHI_AKA"}


def _url_pose(pessoa: Pessoa, dojo: str, pose: str) -> Any:
    return pessoa.get(f"/dojos/{dojo}/poses/{pose}/url")


def _corrigir(pessoa: Pessoa, dojo: str, analise: str, chave: str | None = "corr-1", **corpo: Any) -> Any:
    headers = {} if chave is None else {"Idempotency-Key": chave}
    return pessoa.client.post(
        f"{V1}/dojos/{dojo}/analises/{analise}/correcoes",
        json={"tipo": "inverter_aka_shiro", **corpo},
        headers=headers,
    )


def _analisada(cen: Midia, tipo: str = "luta", chave: str = "c1") -> tuple[str, str, str]:
    """Sessão, pose e análise concluída do kendoca de A."""
    sessao, pose, tarefa = _tarefa(cen, tipo, chave)
    assert _trabalhador(cen.mundo).executar_uma()
    analise: str = cen.a.kendoca.get(f"/dojos/{cen.a.id}/tarefas/{tarefa}").json()["analise_id"]
    return sessao, pose, analise


def _golpes(documento: dict[str, Any]) -> list[tuple[int, str, str, str]]:
    return sorted(
        (
            g["evaluation"]["frames"]["impact"],
            g["evaluation"]["attacker_id"],
            g["evaluation"]["strike_type"],
            g["evaluation"]["decision"]["status"],
        )
        for g in documento["strikes"]
    )


# --- Keypoints por URL (EE2) -------------------------------------------------------------------------------------


def test_url_dos_keypoints(cen: Midia) -> None:
    k, p, dojo = cen.a.kendoca, cen.a.professor, cen.a.id
    sessao = _sessao(k, dojo, "luta")
    pose = _pose(k, dojo, sessao)

    r = _url_pose(k, dojo, pose)
    assert r.status_code == 200, r.text
    url = r.json()
    assert url["metodo"] == "GET" and url["url"].startswith("/api/v1/objetos/")
    # Inteiros, com gzip: o cliente descomprime e recebe o NDJSON enviado; um Range não muda nada.
    resposta = k.client.get(url["url"], headers={"Range": "bytes=0-9"})
    assert resposta.status_code == 200
    assert resposta.headers["content-type"].startswith("application/x-ndjson")
    assert resposta.headers["content-encoding"] == "gzip" and resposta.headers["accept-ranges"] == "none"
    assert resposta.content == LUTA

    # Professor: sem compartilhamento, nada; só com as análises, também não; com os vídeos, sim (resposta 2a).
    assert _codigo(_url_pose(p, dojo, pose)) == "sem-permissao"
    assert _conceder(k, dojo, p).status_code == 201
    assert _codigo(_url_pose(p, dojo, pose)) == "sem-permissao"
    assert _conceder(k, dojo, p, videos=True).status_code == 201
    compartilhada = _url_pose(p, dojo, pose)
    assert compartilhada.status_code == 200
    assert p.client.get(compartilhada.json()["url"]).content == LUTA

    # Outro kendoca e o gestor do dojo, sem compartilhamento: recusa; outro dojo e pose inexistente: não existe.
    assert _codigo(_url_pose(cen.kendoca2, dojo, pose)) == "sem-permissao"
    assert _codigo(_url_pose(cen.a.gestor, dojo, pose)) == "sem-permissao"
    assert _codigo(_url_pose(cen.b.gestor, dojo, pose)) == "nao-encontrado"
    assert _codigo(_url_pose(cen.b.gestor, cen.b.id, pose)) == "nao-encontrado"
    assert _codigo(_url_pose(k, dojo, "00000000-0000-0000-0000-000000000000")) == "nao-encontrado"
    assert _codigo(_url_pose(cen.admin, dojo, pose)) == "nao-encontrado"

    acoes = _acoes(cen.mundo, dojo)
    assert "compartilhamento.lido" in acoes and "acesso.negado" in acoes


# --- Correção de Aka e Shiro (EE3) -------------------------------------------------------------------------------


def test_corrigir_aka_e_shiro(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    _, pose, original = _analisada(cen)
    antes = k.get(f"/dojos/{dojo}/analises/{original}").json()
    assert (antes["substitui_id"], antes["lados_invertidos"]) == (None, False)

    r = _corrigir(k, dojo, original)
    assert r.status_code == 202, r.text
    tarefa = r.json()
    assert (tarefa["pose_id"], tarefa["perfil"], tarefa["total"]) == (pose, "normal", 277)
    repetida = _corrigir(k, dojo, original)
    assert repetida.status_code == 200 and repetida.json()["id"] == tarefa["id"]

    assert _trabalhador(cen.mundo).executar_uma()
    feita = k.get(f"/dojos/{dojo}/tarefas/{tarefa['id']}").json()
    assert feita["situacao"] == "concluida", feita
    corrigida = k.get(f"/dojos/{dojo}/analises/{feita['analise_id']}").json()
    assert (corrigida["substitui_id"], corrigida["lados_invertidos"]) == (original, True)
    assert corrigida["pose_id"] == pose and corrigida["perfil"] == antes["perfil"]

    # Os mesmos golpes, com o atacante trocado; o rastreamento de cada lado troca junto.
    esperado = sorted((q, OUTRO[lado], tipo, veredito) for q, lado, tipo, veredito in _golpes(antes["documento"]))
    assert _golpes(corrigida["documento"]) == esperado
    assert corrigida["documento"]["tracking"]["aka"] == antes["documento"]["tracking"]["shiro"]
    assert corrigida["documento"]["tracking"]["shiro"] == antes["documento"]["tracking"]["aka"]
    eventos = k.get(f"/dojos/{dojo}/analises/{corrigida['id']}/eventos").json()
    assert len(eventos) == len(corrigida["documento"]["strikes"])

    # A original fica como está.
    assert k.get(f"/dojos/{dojo}/analises/{original}").json() == antes

    # Corrigir a corrigida desfaz a troca: os golpes voltam a ser os da original.
    r = _corrigir(k, dojo, corrigida["id"], "corr-2")
    assert r.status_code == 202, r.text
    assert _trabalhador(cen.mundo).executar_uma()
    volta_id = k.get(f"/dojos/{dojo}/tarefas/{r.json()['id']}").json()["analise_id"]
    volta = k.get(f"/dojos/{dojo}/analises/{volta_id}").json()
    assert (volta["substitui_id"], volta["lados_invertidos"]) == (corrigida["id"], False)
    assert _golpes(volta["documento"]) == _golpes(antes["documento"])

    historico = k.get(f"/dojos/{dojo}/historico").json()
    assert {h["analise_id"] for h in historico} == {original, corrigida["id"], volta_id}
    acoes = [a for a in _acoes(cen.mundo, dojo) if a.startswith("analise.")]
    assert acoes.count("analise.correcao_solicitada") == 2


def test_professor_le_a_correcao(cen: Midia) -> None:
    """Quem tem o compartilhamento vê que a análise tem os lados trocados, mas não pede a correção."""
    k, p, dojo = cen.a.kendoca, cen.a.professor, cen.a.id
    _, _, original = _analisada(cen)
    assert _corrigir(k, dojo, original).status_code == 202
    assert _trabalhador(cen.mundo).executar_uma()
    [corrigida] = [h for h in k.get(f"/dojos/{dojo}/historico").json() if h["analise_id"] != original]
    assert _conceder(k, dojo, p).status_code == 201
    lida = p.get(f"/dojos/{dojo}/analises/{corrigida['analise_id']}").json()
    assert (lida["substitui_id"], lida["lados_invertidos"]) == (original, True)
    assert _codigo(_corrigir(p, dojo, original, "do-professor")) == "sem-permissao"


def test_correcao_recusada(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    _, _, luta = _analisada(cen)

    assert _codigo(_corrigir(k, dojo, luta, chave=None)) == "chave-idempotencia-ausente"
    assert _codigo(_corrigir(k, dojo, luta, tipo="outra")) == "entrada-invalida"
    assert _codigo(_corrigir(cen.kendoca2, dojo, luta)) == "sem-permissao"
    assert _codigo(_corrigir(cen.a.gestor, dojo, luta)) == "sem-permissao"
    assert _codigo(_corrigir(cen.b.gestor, dojo, luta)) == "nao-encontrado"
    assert _codigo(_corrigir(k, dojo, "00000000-0000-0000-0000-000000000000")) == "nao-encontrado"

    # Treino não tem Aka e Shiro.
    _, _, treino = _analisada(cen, "treino", "c-treino")
    assert _codigo(_corrigir(k, dojo, treino, "corr-treino")) == "correcao-indisponivel"

    # A mesma chave noutro pedido (de análise ou de correção) é conflito.
    assert _corrigir(k, dojo, luta, "corr-x").status_code == 202
    sessao = _sessao(k, dojo, "luta")
    outra = _pose(k, dojo, sessao, ndjson(quadros_luta(2)))
    assert _codigo(_pedir(k, dojo, sessao, {"pose_id": outra}, "corr-x")) == "idempotencia-conflito"
    assert _codigo(_corrigir(k, dojo, treino, "corr-x")) == "idempotencia-conflito"


def test_correcao_de_analise_sem_keypoints(cen: Midia) -> None:
    """Análise sem keypoints (de antes da F06-06) não tem o que reanalisar."""
    k, dojo = cen.a.kendoca, cen.a.id
    _, _, luta = _analisada(cen)
    cen.mundo.sql("UPDATE app.analise SET pose_id = NULL WHERE id = :a", a=luta)
    assert _codigo(_corrigir(k, dojo, luta)) == "correcao-indisponivel"
