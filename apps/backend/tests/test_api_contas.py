"""Contas da plataforma e do dojo (#281, etapa 2; decisões CT1 a CT7). Contas e dados sintéticos."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import httpx
import pytest
import test_api_dojos
from test_api_dojos import V1, Cenario, Mundo, Pessoa, _codigo

from senpai_backend.identidade.mascara import mascarar
from senpai_backend.identidade.servico import idade, nascidos_depois

mundo = test_api_dojos.mundo
cen = test_api_dojos.cen

DA_PLATAFORMA = {
    "id",
    "nome",
    "email",
    "menor",
    "situacao",
    "graduacao",
    "criado_em",
    "mfa_ativo",
    "administrador",
    "dojos",
}
DO_DOJO = {"usuario_id", "nome", "email", "menor", "graduacao", "papeis", "perfis", "desde"}


def _contas(quem: Pessoa, **params: Any) -> httpx.Response:
    return quem.client.get(f"{V1}/admin/contas", params=params)


def _emails(quem: Pessoa, **params: Any) -> set[str]:
    r = _contas(quem, **params)
    assert r.status_code == 200, r.text
    return {c["email"] for c in r.json()}


def _do_dojo(quem: Pessoa, dojo: str, **params: Any) -> httpx.Response:
    return quem.client.get(f"{V1}/dojos/{dojo}/contas", params=params)


def _auditadas(m: Mundo, acao: str) -> list[tuple[Any, ...]]:
    return m.sql("SELECT ator_id, dojo_id, alvo_tipo, alvo_id FROM app.auditoria WHERE acao = :a", a=acao)


def _tornar_menor(m: Mundo, pessoa: Pessoa) -> None:
    nascimento = date(m.relogio.agora.year - 15, 1, 1)
    m.sql("UPDATE app.usuario SET data_nascimento = :d WHERE id = :u", d=nascimento, u=pessoa.id)


def test_limite_da_menoridade_e_mascara() -> None:
    # A mesma conta de `idade`, dia a dia em volta do limite, também em 29 de fevereiro.
    for hoje in (date(2026, 12, 27), date(2028, 2, 29), date(2027, 2, 28), date(2027, 3, 1)):
        limite = nascidos_depois(hoje, 18)
        for dias in range(-3, 4):
            nascimento = limite + timedelta(days=dias)
            assert (nascimento > limite) == (idade(nascimento, hoje) < 18), (hoje, nascimento)
    assert mascarar("aiko@example.org") == "a•••@example.org"


@pytest.mark.postgres
def test_administrador_ve_todas_as_contas(cen: Cenario) -> None:
    m, admin, a, b = cen.mundo, cen.admin, cen.a, cen.b
    m.sql("UPDATE app.usuario SET graduacao = 'dan2' WHERE id = :u", u=a.gestor.id)
    m.sql(
        "INSERT INTO app.vinculo_dojo (usuario_id, dojo_id, papel, situacao) VALUES (:u, :d, 'professor', 'ativo'), "
        "(:u, :b, 'professor', 'ativo'), (:u, :b, 'gestor', 'pendente')",
        u=a.gestor.id,
        d=a.id,
        b=b.id,
    )
    r = _contas(admin)
    assert r.status_code == 200, r.text
    contas = {c["id"]: c for c in r.json()}
    assert len(contas) == 8 and all(set(c) == DA_PLATAFORMA for c in contas.values())
    assert "1990" not in r.text  # a data de nascimento nunca sai
    gestor = contas[str(a.gestor.id)]
    assert gestor | {"criado_em": None} == {
        "id": str(a.gestor.id),
        "nome": "Gestora",
        "email": a.gestor.email,
        "menor": False,
        "situacao": "ativa",
        "graduacao": "dan2",
        "criado_em": None,
        "mfa_ativo": True,
        "administrador": False,
        "dojos": [
            {"id": a.id, "nome": "Dojo a", "papeis": ["gestor", "professor"], "perfis": []},
            {"id": b.id, "nome": "Dojo b", "papeis": ["professor"], "perfis": []},
        ],
    }
    assert contas[str(admin.id)]["administrador"] is True
    assert contas[str(cen.fora.id)]["dojos"] == []
    # Uma linha na auditoria por consulta, sem dojo nem alvo.
    assert _auditadas(m, "plataforma.contas_consultadas") == [(admin.id, None, "usuario", None)]
    # A consulta não deixa um dojo declarado: o administrador continua sem ver outro dojo sem abri-lo.
    m.sql("UPDATE app.credencial SET mfa_ativado_em = NULL WHERE usuario_id = :u", u=cen.fora.id)
    assert {c["id"]: c for c in _contas(admin).json()}[str(cen.fora.id)]["mfa_ativo"] is False


@pytest.mark.postgres
def test_busca_filtros_e_paginas(cen: Cenario) -> None:
    m, admin, a, b = cen.mundo, cen.admin, cen.a, cen.b
    do_a = {a.gestor.email, a.professor.email, a.kendoca.email}
    assert _emails(admin, busca=" KENDOCA ") == {a.kendoca.email, b.kendoca.email}
    assert _emails(admin, busca="gestora@EXAMPLE") == {a.gestor.email}
    # Os curingas do SQL são texto comum.
    assert _emails(admin, busca="%") == _emails(admin, busca="_") == set()
    assert len(_emails(admin, busca="")) == 8
    assert _emails(admin, dojo_id=a.id) == do_a
    assert _emails(admin, dojo_id=str(cen.fora.id)) == set()
    assert _emails(admin, sem_dojo=True) == {admin.email, cen.fora.email}
    assert _emails(admin, sem_dojo=True, busca="fora") == {cen.fora.email}
    # O vínculo encerrado não conta; a conta suspensa e a excluída.
    assert a.gestor.delete(f"/dojos/{a.id}/vinculos/{a.vinculos['kendoca']}").status_code == 204
    assert _emails(admin, dojo_id=a.id) == do_a - {a.kendoca.email}
    m.sql("UPDATE app.usuario SET situacao = 'suspensa' WHERE id = :u", u=b.kendoca.id)
    m.sql("UPDATE app.usuario SET situacao = 'excluida' WHERE id = :u", u=b.professor.id)
    assert _emails(admin, situacao="suspensa") == {b.kendoca.email}
    assert _emails(admin, situacao="excluida") == set() and b.professor.email not in _emails(admin)

    # Páginas: da mais nova para a mais antiga, sem repetir nem pular, também com o mesmo instante.
    m.sql("UPDATE app.usuario SET criado_em = '2026-12-01T10:00:00Z' WHERE id IN (:x, :y)", x=admin.id, y=cen.fora.id)
    todas = [c["id"] for c in _contas(admin).json()]
    vistas: list[str] = []
    pagina: dict[str, Any] = {"limite": 3}
    while lote := _contas(admin, **pagina).json():
        vistas += [c["id"] for c in lote]
        pagina |= {"antes": lote[-1]["criado_em"], "antes_id": lote[-1]["id"]}
    assert vistas == todas and len(todas) == 7
    assert _contas(admin, antes="2026-12-01T10:00:00Z").json() == []
    for invalido in ({"limite": 0}, {"limite": 101}, {"situacao": "outra"}, {"dojo_id": "x"}, {"busca": "a" * 321}):
        assert _codigo(_contas(admin, **invalido)) == "entrada-invalida"


@pytest.mark.postgres
def test_menor(cen: Cenario) -> None:
    m, admin, a = cen.mundo, cen.admin, cen.a
    _tornar_menor(m, a.kendoca)
    [menor] = _contas(admin, busca="Kendocaa").json()
    assert menor["menor"] is True and menor["email"] == "k•••@example.org"
    # Parte do e-mail não acha o menor (revelaria o que a máscara esconde); o e-mail inteiro, sim.
    m.sql("UPDATE app.usuario SET nome = 'Aiko' WHERE id = :u", u=a.kendoca.id)
    assert _contas(admin, busca="kendocaa@").json() == []
    assert [c["nome"] for c in _contas(admin, busca=a.kendoca.email).json()] == ["Aiko"]

    r = _do_dojo(a.gestor, a.id)
    [do_dojo] = [c for c in r.json() if c["menor"]]
    assert (do_dojo["nome"], do_dojo["email"]) == ("Aiko", None)
    assert a.kendoca.email not in r.text


@pytest.mark.postgres
def test_gestor_ve_as_contas_do_dojo(cen: Cenario) -> None:
    m, a, b = cen.mundo, cen.a, cen.b
    m.sql(
        "INSERT INTO app.vinculo_dojo (usuario_id, dojo_id, papel, situacao) VALUES (:u, :a, 'professor', 'ativo'), "
        "(:u, :b, 'professor', 'ativo')",
        u=a.gestor.id,
        a=a.id,
        b=b.id,
    )
    r = _do_dojo(a.gestor, a.id)
    assert r.status_code == 200, r.text
    contas = {c["email"]: c for c in r.json()}
    assert set(contas) == {a.gestor.email, a.professor.email, a.kendoca.email}
    # Uma linha por pessoa; nada da situação da conta nem dos outros dojos.
    assert all(set(c) == DO_DOJO for c in contas.values()) and b.id not in r.text
    assert contas[a.gestor.email]["papeis"] == ["gestor", "professor"]
    assert [c["nome"] for c in _do_dojo(a.gestor, a.id, busca="PROF").json()] == ["Professora"]
    assert _do_dojo(a.gestor, a.id, busca="@example").json() == []  # só por nome
    assert len(_do_dojo(cen.admin, a.id).json()) == 3
    assert [linha[1:] for linha in _auditadas(m, "dojo.contas_consultadas")] == [
        (contas_dojo, "dojo", contas_dojo) for contas_dojo in [m.sql("SELECT CAST(:d AS uuid)", d=a.id)[0][0]] * 4
    ]


@pytest.mark.postgres
def test_quem_nao_ve(cen: Cenario) -> None:
    a, b = cen.a, cen.b
    for pessoa in (a.gestor, a.professor, a.kendoca, cen.fora):
        assert _codigo(_contas(pessoa)) == "sem-permissao"
    for pessoa in (a.professor, a.kendoca):
        assert _codigo(_do_dojo(pessoa, a.id)) == "sem-permissao"
    for pessoa in (b.gestor, cen.fora):
        assert _codigo(_do_dojo(pessoa, a.id)) == "nao-encontrado"
    assert _codigo(cen.mundo.cliente().get(f"{V1}/admin/contas")) == "nao-autenticado"
    assert _auditadas(cen.mundo, "plataforma.contas_consultadas") == []
    assert _auditadas(cen.mundo, "dojo.contas_consultadas") == []
