"""Atividades, metas e pareceres pela API (F06-07b, #117; decisão T5).

O cenário das análises (F06-06): dois dojos, A e B, um segundo kendoca em A e os perfis do legado registrados. O
compartilhamento é o da F06-07a.
"""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
import test_api_analises
from test_api_compartilhamento import _conceder, _get, _luta
from test_api_dojos import _codigo
from test_api_midia import Midia, _acoes, _sessao

pytestmark = pytest.mark.postgres

# As mesmas fixtures das análises.
mundo = test_api_analises.mundo
cen = test_api_analises.cen


def _passo(cen: Midia) -> None:
    """Avança o relógio, para a ordem por data ser estável."""
    cen.mundo.relogio.agora += timedelta(seconds=1)


# --- Atividades ---------------------------------------------------------------------------------------------


def test_atividades(cen: Midia) -> None:
    k, p, g, dojo = cen.a.kendoca, cen.a.professor, cen.a.gestor, cen.a.id
    caminho = f"/dojos/{dojo}/atividades"

    r = p.post(caminho, {"titulo": "  Keiko de sábado  ", "descricao": "Kihon e kirikaeshi", "data": "2026-12-19"})
    assert r.status_code == 201, r.text
    do_professor = r.json()
    assert (do_professor["titulo"], do_professor["data"], do_professor["autor_nome"]) == (
        "Keiko de sábado",
        "2026-12-19",
        "Professora",
    )
    _passo(cen)
    do_gestor = g.post(caminho, {"titulo": "Shinsa"}).json()
    assert (do_gestor["descricao"], do_gestor["data"], do_gestor["cancelada_em"]) == (None, None, None)

    # Só professor e gestor criam; quem não é do dojo nem o enxerga.
    assert _codigo(k.post(caminho, {"titulo": "x"})) == "sem-permissao"
    for fora in (cen.admin, cen.fora, cen.b.gestor):
        assert _codigo(fora.post(caminho, {"titulo": "x"})) == "nao-encontrado"
        assert _codigo(fora.get(caminho)) == "nao-encontrado"
    for corpo in ({"titulo": "   "}, {"titulo": "x" * 201}, {"titulo": "x", "descricao": "x" * 4001}):
        assert _codigo(p.post(caminho, corpo)) == "entrada-invalida"

    # Todo membro ativo vê, da mais nova para a mais antiga.
    for pessoa in (k, cen.kendoca2, p, g):
        assert [a["id"] for a in pessoa.get(caminho).json()] == [do_gestor["id"], do_professor["id"]]
    assert [a["id"] for a in _get(k, caminho, antes=do_gestor["criada_em"]).json()] == [do_professor["id"]]
    assert [a["id"] for a in _get(k, caminho, limite="1").json()] == [do_gestor["id"]]

    # Cancela quem criou, ou um gestor; não apaga.
    assert _codigo(p.delete(f"{caminho}/{do_gestor['id']}")) == "sem-permissao"
    assert _codigo(k.delete(f"{caminho}/{do_gestor['id']}")) == "sem-permissao"
    assert g.delete(f"{caminho}/{do_professor['id']}").status_code == 204
    assert _codigo(p.delete(f"{caminho}/{do_professor['id']}")) == "atividade-cancelada"
    assert g.delete(f"{caminho}/{do_gestor['id']}").status_code == 204
    assert _codigo(g.delete(f"{caminho}/{uuid.uuid4()}")) == "nao-encontrado"
    assert all(a["cancelada_em"] for a in k.get(caminho).json())

    acoes = _acoes(cen.mundo, dojo)
    assert acoes.count("atividade.criada") == 2 and acoes.count("atividade.cancelada") == 2
    assert "sábado" not in str(cen.mundo.sql("SELECT * FROM app.auditoria"))


# --- Metas --------------------------------------------------------------------------------------------------


def test_metas(cen: Midia) -> None:
    k, p, g, dojo, mundo = cen.a.kendoca, cen.a.professor, cen.a.gestor, cen.a.id, cen.mundo
    criar = f"/dojos/{dojo}/kendocas/{k.id}/metas"
    lista = f"/dojos/{dojo}/metas"

    # Sem compartilhamento, o professor não cria nem lê.
    assert _codigo(p.post(criar, {"titulo": "Melhorar o zanshin"})) == "sem-permissao"
    assert _codigo(_get(p, lista, kendoca_id=str(k.id))) == "sem-permissao"
    assert _conceder(k, dojo, p).status_code == 201

    r = p.post(criar, {"titulo": " Melhorar o zanshin ", "descricao": "Depois de cada men", "prazo": "2027-01-31"})
    assert r.status_code == 201, r.text
    meta = r.json()
    assert (meta["titulo"], meta["situacao"], meta["prazo"], meta["encerrada_em"]) == (
        "Melhorar o zanshin",
        "aberta",
        "2027-01-31",
        None,
    )
    assert (meta["kendoca_id"], meta["professor_id"], meta["professor_nome"]) == (str(k.id), str(p.id), "Professora")
    _passo(cen)
    outra = p.post(criar, {"titulo": "Kirikaeshi diário"}).json()

    # Só o professor: nem gestor sem o papel, nem o próprio aluno; nem meta para si mesmo.
    assert _conceder(k, dojo, g).status_code == 201
    assert _codigo(g.post(criar, {"titulo": "x"})) == "sem-permissao"
    assert _codigo(k.post(criar, {"titulo": "x"})) == "sem-permissao"
    assert _codigo(p.post(f"/dojos/{dojo}/kendocas/{p.id}/metas", {"titulo": "x"})) == "sem-permissao"
    assert _codigo(cen.admin.post(criar, {"titulo": "x"})) == "nao-encontrado"

    # O aluno e quem tem o compartilhamento leem; outro aluno, não.
    assert [m["id"] for m in k.get(lista).json()] == [outra["id"], meta["id"]]
    assert _get(p, lista, kendoca_id=str(k.id)).json() == k.get(lista).json()
    assert len(_get(g, lista, kendoca_id=str(k.id)).json()) == 2
    assert _codigo(_get(cen.kendoca2, lista, kendoca_id=str(k.id))) == "sem-permissao"
    assert cen.kendoca2.get(lista).json() == []

    # Só a situação muda, pelo professor que criou.
    alterar = f"{lista}/{meta['id']}"
    assert _codigo(k.patch(alterar, {"situacao": "concluida"})) == "sem-permissao"
    assert _codigo(p.patch(alterar, {"situacao": "aberta"})) == "entrada-invalida"
    _passo(cen)
    feita = p.patch(alterar, {"situacao": "concluida"}).json()
    assert feita["situacao"] == "concluida" and feita["encerrada_em"] is not None
    assert _codigo(p.patch(alterar, {"situacao": "cancelada"})) == "meta-encerrada"
    assert _codigo(p.patch(f"{lista}/{uuid.uuid4()}", {"situacao": "cancelada"})) == "nao-encontrado"

    # Outro professor com o compartilhamento (a conta sem dojo, convidada agora) não altera a meta de outro.
    segundo = cen.fora
    mundo.convidar(g, dojo, segundo, "professor")
    assert _conceder(k, dojo, segundo).status_code == 201
    assert _codigo(segundo.patch(f"{lista}/{outra['id']}", {"situacao": "cancelada"})) == "sem-permissao"

    # Revogado o compartilhamento, o professor não altera nem lê; o aluno continua vendo.
    [ao_professor] = [c for c in k.get(f"/dojos/{dojo}/compartilhamentos").json() if c["pessoa"]["id"] == str(p.id)]
    assert k.delete(f"/dojos/{dojo}/compartilhamentos/{ao_professor['id']}").status_code == 204
    assert _codigo(p.patch(f"{lista}/{outra['id']}", {"situacao": "cancelada"})) == "sem-permissao"
    assert _codigo(_get(p, lista, kendoca_id=str(k.id))) == "sem-permissao"
    assert len(k.get(lista).json()) == 2

    acoes = _acoes(mundo, dojo)
    assert acoes.count("meta.criada") == 2 and acoes.count("meta.alterada") == 1
    assert "zanshin" not in str(mundo.sql("SELECT * FROM app.auditoria"))


# --- Pareceres ----------------------------------------------------------------------------------------------


def test_pareceres(cen: Midia) -> None:
    k, p, dojo, mundo = cen.a.kendoca, cen.a.professor, cen.a.id, cen.mundo
    luta = _luta(cen, video=False)
    criar = f"/dojos/{dojo}/kendocas/{k.id}/pareceres"
    lista = f"/dojos/{dojo}/pareceres"

    assert _codigo(p.post(criar, {"tipo": "feedback", "texto": "x"})) == "sem-permissao"
    assert _conceder(k, dojo, p).status_code == 201

    r = p.post(criar, {"tipo": "avaliacao", "texto": " Bom men; falta zanshin ", "analise_id": luta.analise})
    assert r.status_code == 201, r.text
    avaliacao = r.json()
    assert (avaliacao["tipo"], avaliacao["texto"], avaliacao["analise_id"], avaliacao["sessao_id"]) == (
        "avaliacao",
        "Bom men; falta zanshin",
        luta.analise,
        None,
    )
    assert (avaliacao["autor_id"], avaliacao["autor_nome"], avaliacao["kendoca_id"]) == (
        str(p.id),
        "Professora",
        str(k.id),
    )
    _passo(cen)
    feedback = p.post(criar, {"tipo": "feedback", "texto": "Boa sessão", "sessao_id": luta.sessao}).json()
    assert feedback["sessao_id"] == luta.sessao
    _passo(cen)
    solto = p.post(criar, {"tipo": "feedback", "texto": "Continue assim"}).json()

    # A ligação tem de ser com uma sessão ou análise do próprio aluno, e só uma.
    sessao_de_outro = _sessao(cen.kendoca2, dojo, "luta")
    for corpo in (
        {"sessao_id": luta.sessao, "analise_id": luta.analise},
        {"analise_id": str(uuid.uuid4())},
        {"sessao_id": str(uuid.uuid4())},
        {"sessao_id": sessao_de_outro},
    ):
        assert _codigo(p.post(criar, {"tipo": "feedback", "texto": "x", **corpo})) == "ligacao-invalida", corpo
    for corpo in (
        {"tipo": "nota", "texto": "x"},
        {"tipo": "feedback", "texto": "  "},
        {"tipo": "feedback", "texto": "x" * 4001},
    ):
        assert _codigo(p.post(criar, corpo)) == "entrada-invalida"
    assert _codigo(k.post(criar, {"tipo": "feedback", "texto": "x"})) == "sem-permissao"
    assert _codigo(cen.fora.post(criar, {"tipo": "feedback", "texto": "x"})) == "nao-encontrado"

    # O aluno e quem tem o compartilhamento leem, do mais novo para o mais antigo.
    ids = [solto["id"], feedback["id"], avaliacao["id"]]
    assert [x["id"] for x in k.get(lista).json()] == ids
    assert [x["id"] for x in _get(p, lista, kendoca_id=str(k.id)).json()] == ids
    assert [x["id"] for x in _get(k, lista, antes=solto["criada_em"]).json()] == ids[1:]
    assert _codigo(_get(cen.kendoca2, lista, kendoca_id=str(k.id))) == "sem-permissao"

    # Revogado o compartilhamento, o professor não escreve mais.
    [c] = k.get(f"/dojos/{dojo}/compartilhamentos").json()
    assert k.delete(f"/dojos/{dojo}/compartilhamentos/{c['id']}").status_code == 204
    assert _codigo(p.post(criar, {"tipo": "feedback", "texto": "x"})) == "sem-permissao"
    assert len(k.get(lista).json()) == 3

    assert _acoes(mundo, dojo).count("parecer.criado") == 3
    assert "zanshin" not in str(mundo.sql("SELECT * FROM app.auditoria"))
