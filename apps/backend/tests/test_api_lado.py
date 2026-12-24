"""Lado do kendoca na luta (#194).

- **Sessão:** o kendoca diz, ao criar a luta, se é Aka ou Shiro, ou não diz (nulo, "não sei"); só o titular muda
  depois. O treino nunca tem lado.
- **Histórico:** cada luta traz o lado da sessão e os golpes por veredito de cada lado, contados pelo `attacker_id`
  do documento; `sem_substituidas` deixa de fora a análise que uma correção de Aka e Shiro substituiu.

O cenário é o dos testes de análises (`test_api_analises.py`): dois dojos, A e B, e um segundo kendoca em A.
"""

from __future__ import annotations

from typing import Any

import pytest
import test_api_analises
from test_api_analises import _tarefa, _trabalhador
from test_api_compartilhamento import _conceder
from test_api_dojos import V1, Pessoa, _codigo
from test_api_midia import Midia, _acoes, _sessao
from test_api_resultado import _analisada, _corrigir

from senpai_backend.api.rotas.analises import contagem_por_lado, contagem_por_lado_fundida

mundo = test_api_analises.mundo
cen = test_api_analises.cen

ZERO = {"VALIDO": 0, "INVALIDO": 0, "INCONCLUSIVO": 0, "INDETERMINADO": 0}


def _mudar(pessoa: Pessoa, dojo: str, sessao: str, corpo: dict[str, Any]) -> Any:
    return pessoa.patch(f"/dojos/{dojo}/sessoes/{sessao}", corpo)


def _criar(pessoa: Pessoa, dojo: str, corpo: dict[str, Any]) -> Any:
    return pessoa.post(f"/dojos/{dojo}/sessoes", corpo)


# --- Contagem por lado, sem banco --------------------------------------------------------------------------------


def test_contagem_por_lado() -> None:
    def golpe(lado: Any, situacao: Any) -> dict[str, Any]:
        return {"evaluation": {"attacker_id": lado, "decision": {"status": situacao}}}

    documento = {
        "strikes": [
            golpe("AKA", "VALIDO"),
            golpe("AKA", "VALIDO"),
            golpe("SHIRO", "INVALIDO"),
            golpe("SHIRO", "INCONCLUSIVO"),
            golpe("OUTRO", "VALIDO"),  # lado desconhecido: fica fora
            golpe("AKA", "OUTRO"),  # veredito desconhecido: fica fora
            {},
        ],
        "undetermined": [{"attacker_id": "SHIRO"}, {"attacker_id": "AKA"}, {"attacker_id": None}, {}],
    }
    assert contagem_por_lado(documento) == {
        "AKA": {**ZERO, "VALIDO": 2, "INDETERMINADO": 1},
        "SHIRO": {**ZERO, "INVALIDO": 1, "INCONCLUSIVO": 1, "INDETERMINADO": 1},
    }
    assert contagem_por_lado({}) == {"AKA": ZERO, "SHIRO": ZERO}


def test_contagem_por_lado_da_fundida() -> None:
    """Na fundida, `attacker_id` e `status` ficam no próprio golpe; não há indeterminado à parte (F08-05b, R4)."""
    documento = {
        "strikes": [
            {"attacker_id": "AKA", "status": "VALIDO"},
            {"attacker_id": "SHIRO", "status": "INCONCLUSIVO"},
            {"attacker_id": "SHIRO", "status": "INVALIDO"},
            {"attacker_id": "OUTRO", "status": "VALIDO"},
            {"attacker_id": "AKA", "status": "INDETERMINADO"},
            {},
        ]
    }
    assert contagem_por_lado_fundida(documento) == {
        "AKA": {**ZERO, "VALIDO": 1, "INDETERMINADO": 1},
        "SHIRO": {**ZERO, "INVALIDO": 1, "INCONCLUSIVO": 1},
    }
    assert contagem_por_lado_fundida({}) == {"AKA": ZERO, "SHIRO": ZERO}


# --- Sessão ------------------------------------------------------------------------------------------------------


@pytest.mark.postgres
def test_lado_na_criacao_e_na_troca(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    r = _criar(k, dojo, {"tipo": "luta", "lado": "AKA"})
    assert r.status_code == 201, r.text
    luta = r.json()
    assert luta["lado"] == "AKA"
    assert k.get(f"/dojos/{dojo}/sessoes/{luta['id']}").json()["lado"] == "AKA"
    sem_lado = _criar(k, dojo, {"tipo": "luta"}).json()
    assert sem_lado["lado"] is None
    treino = _sessao(k, dojo, "treino")
    assert {s["id"]: s["lado"] for s in k.get(f"/dojos/{dojo}/sessoes").json()} == {
        luta["id"]: "AKA",
        sem_lado["id"]: None,
        treino: None,
    }

    # Treino com lado, lado fora da lista: entrada inválida, nada criado.
    assert _codigo(_criar(k, dojo, {"tipo": "treino", "lado": "SHIRO"})) == "entrada-invalida"
    assert _codigo(_criar(k, dojo, {"tipo": "luta", "lado": "VERMELHO"})) == "entrada-invalida"
    assert len(k.get(f"/dojos/{dojo}/sessoes").json()) == 3

    # O titular muda o lado, ou volta a "não sei"; o corpo precisa dizer o lado, mesmo nulo.
    r = _mudar(k, dojo, luta["id"], {"lado": "SHIRO"})
    assert r.status_code == 200, r.text
    assert (r.json()["id"], r.json()["lado"]) == (luta["id"], "SHIRO")
    assert _mudar(k, dojo, luta["id"], {"lado": None}).json()["lado"] is None
    assert k.get(f"/dojos/{dojo}/sessoes/{luta['id']}").json()["lado"] is None
    assert _codigo(_mudar(k, dojo, luta["id"], {})) == "entrada-invalida"
    assert _codigo(_mudar(k, dojo, luta["id"], {"lado": "aka"})) == "entrada-invalida"

    # O treino não tem lado, nem pela API, nem direto no banco.
    r = _mudar(k, dojo, treino, {"lado": "AKA"})
    assert r.status_code == 409 and _codigo(r) == "sessao-nao-e-luta"
    with pytest.raises(Exception, match="ck_sessao_analise_lado_so_em_luta"):
        cen.mundo.sql(f"UPDATE app.sessao_analise SET lado = 'AKA' WHERE id = '{treino}'")
    with pytest.raises(Exception, match="ck_sessao_analise_lado"):
        cen.mundo.sql(f"UPDATE app.sessao_analise SET lado = 'aka' WHERE id = '{luta['id']}'")

    assert _acoes(cen.mundo, dojo).count("sessao.lado_alterado") == 2


@pytest.mark.postgres
def test_mudar_lado_permissoes(cen: Midia) -> None:
    k, p, dojo = cen.a.kendoca, cen.a.professor, cen.a.id
    luta = _criar(k, dojo, {"tipo": "luta", "lado": "AKA"}).json()["id"]
    # Quem tem o compartilhamento lê a sessão, mas não muda o lado.
    assert _conceder(k, dojo, p).status_code == 201
    assert p.get(f"/dojos/{dojo}/sessoes/{luta}").json()["lado"] == "AKA"
    esperado = {
        "professor A, com o compartilhamento": (p, "sem-permissao"),
        "gestor A": (cen.a.gestor, "sem-permissao"),
        "outro kendoca de A": (cen.kendoca2, "sem-permissao"),
        "kendoca B": (cen.b.kendoca, "nao-encontrado"),
        "administrador": (cen.admin, "nao-encontrado"),
        "sem vínculo": (cen.fora, "nao-encontrado"),
    }
    for quem, (pessoa, codigo) in esperado.items():
        assert _codigo(_mudar(pessoa, dojo, luta, {"lado": "SHIRO"})) == codigo, quem
    # Pelo dojo B, a sessão de A não existe; nem uma sessão inexistente.
    assert _codigo(_mudar(cen.b.kendoca, cen.b.id, luta, {"lado": "SHIRO"})) == "nao-encontrado"
    nada = "00000000-0000-0000-0000-000000000000"
    assert _codigo(_mudar(k, dojo, nada, {"lado": "SHIRO"})) == "nao-encontrado"
    assert k.get(f"/dojos/{dojo}/sessoes/{luta}").json()["lado"] == "AKA"
    assert "sessao.lado_alterado" not in _acoes(cen.mundo, dojo)


# --- Histórico ---------------------------------------------------------------------------------------------------


@pytest.mark.postgres
def test_historico_por_lado_e_sem_substituidas(cen: Midia) -> None:
    k, dojo = cen.a.kendoca, cen.a.id
    sessao, _, original = _analisada(cen)
    [item] = k.get(f"/dojos/{dojo}/historico").json()
    assert item["lado"] is None
    por_lado = item["contagem_por_lado"]
    documento = k.get(f"/dojos/{dojo}/analises/{original}").json()["documento"]
    assert por_lado == contagem_por_lado(documento)
    # Os dois lados somados dão o `counts` do documento, que não muda.
    assert {v: por_lado["AKA"][v] + por_lado["SHIRO"][v] for v in ZERO} == item["contagem"] == documento["counts"]

    assert _mudar(k, dojo, sessao, {"lado": "SHIRO"}).status_code == 200
    [item] = k.get(f"/dojos/{dojo}/historico").json()
    assert item["lado"] == "SHIRO"

    # A correção troca os lados no documento novo; sem `sem_substituidas`, as duas aparecem.
    r = _corrigir(k, dojo, original)
    assert r.status_code == 202, r.text
    assert _trabalhador(cen.mundo).executar_uma()
    corrigida = k.get(f"/dojos/{dojo}/tarefas/{r.json()['id']}").json()["analise_id"]
    todas = k.get(f"/dojos/{dojo}/historico").json()
    assert [h["analise_id"] for h in todas] == [corrigida, original]
    assert todas[0]["contagem_por_lado"] == {"AKA": por_lado["SHIRO"], "SHIRO": por_lado["AKA"]}
    assert {h["lado"] for h in todas} == {"SHIRO"}

    sem = k.client.get(f"{V1}/dojos/{dojo}/historico", params={"sem_substituidas": "true"}).json()
    assert [h["analise_id"] for h in sem] == [corrigida]

    # O treino não tem lado nem contagem por lado; e não é substituído por nada.
    trechos = [{"inicio_ms": 0, "fim_ms": 4000, "modalidade": "kihon"}]
    _, _, tarefa = _tarefa(cen, "treino", "c2", trechos_ms=trechos)
    assert _trabalhador(cen.mundo).executar_uma()
    treino = k.get(f"/dojos/{dojo}/tarefas/{tarefa}").json()["analise_id"]
    sem = k.client.get(f"{V1}/dojos/{dojo}/historico", params={"sem_substituidas": "true"}).json()
    assert [h["analise_id"] for h in sem] == [treino, corrigida]
    assert (sem[0]["lado"], sem[0]["contagem_por_lado"]) == (None, None)
