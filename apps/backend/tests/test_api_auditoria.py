"""Auditoria da plataforma (#281, etapa 3; decisões AU1 a AU9). Contas e dados sintéticos."""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any

import httpx
import pytest
import test_api_dojos
from test_api_dojos import V1, Cenario, Pessoa, _codigo

import senpai_backend
from senpai_backend.administracao.trilha import PREFIXOS
from senpai_backend.models.dominio import IA_TASK_KINDS, TASK_KINDS

mundo = test_api_dojos.mundo
cen = test_api_dojos.cen

CAMPOS = {
    "id",
    "em",
    "acao",
    "ator_id",
    "ator_nome",
    "dojo_id",
    "dojo_nome",
    "alvo_tipo",
    "alvo_id",
    "alvo_nome",
}


def _trilha(quem: Pessoa, **params: Any) -> httpx.Response:
    return quem.client.get(f"{V1}/admin/auditoria", params=params)


def _lista(quem: Pessoa, **params: Any) -> list[dict[str, Any]]:
    r = _trilha(quem, **({"limite": 100} | params))
    assert r.status_code == 200, r.text
    registros: list[dict[str, Any]] = r.json()
    assert all(set(registro) == CAMPOS for registro in registros)
    return registros


def _acoes(registros: list[dict[str, Any]]) -> set[str]:
    return {registro["acao"] for registro in registros}


def test_toda_acao_tem_um_grupo_so() -> None:
    """As ações escritas no código, pelo trecho antes do ponto, e as dos tipos de tarefa (`exportacao.falhou`)."""
    prefixos = [prefixo for grupo in PREFIXOS.values() for prefixo in grupo]
    assert len(prefixos) == len(set(prefixos))
    padrao = re.compile(
        r"""(?:auditar|registrar)\(\s*(?:(?:self\._)?db,\s*)?f?["']([a-z_-]+)\."""
        r"""|INSERT INTO app\.auditoria[^;]*?'([a-z_-]+)\.|AUDIT_ACTION = "([a-z_-]+)"""
    )
    raiz = Path(senpai_backend.__file__).parent
    achados = {
        next(trecho for trecho in achado if trecho)
        for arquivo in raiz.rglob("*.py")
        for achado in padrao.findall(arquivo.read_text(encoding="utf-8"))
    }
    assert {"identidade", "plataforma", "laboratorio", "convite", "privacidade"} <= achados
    assert (achados | set(TASK_KINDS)) - set(prefixos) == set()


def _acoes_do_codigo() -> set[str]:
    """As ações que o backend grava, tiradas do texto do código."""
    raiz = Path(senpai_backend.__file__).parent
    textos = {a.relative_to(raiz).as_posix(): a.read_text(encoding="utf-8") for a in raiz.rglob("*.py")}
    prefixos = "|".join(re.escape(p) for grupo in PREFIXOS.values() for p in grupo)
    acoes = {a for t in textos.values() for a in re.findall(rf"""["']((?:{prefixos})\.[a-z_]+)["']""", t)}
    acoes |= {a for t in textos.values() for a in re.findall(r'AUDIT_ACTION = "([a-z_-]+)"', t)}
    # Os serviços que põem o prefixo: `_auditar("logout", ...)`; na identidade, a recusa também recebe a ação.
    for prefixo, arquivo in (
        ("identidade", "identidade/servico.py"),
        ("laboratorio", "laboratorio/servico.py"),
        ("laboratorio", "laboratorio/extracoes.py"),
        ("laboratorio", "laboratorio/lutadores.py"),
        ("laboratorio", "laboratorio/busca.py"),
        ("laboratorio", "laboratorio/curadoria.py"),
    ):
        achadas = re.findall(
            r'_auditar\("([a-z_]+)"|acao: str = "([a-z_]+)"|_falha_mfa\(auth, "[^"]+", "([a-z_]+)"', textos[arquivo]
        )
        acoes |= {f"{prefixo}.{nome}" for achada in achadas for nome in achada if nome}
    # As das tarefas, pelo tipo: `f"{tipo}.falhou"`.
    for arquivo, tipos in (("analises/fila.py", TASK_KINDS), ("preparacao/tarefas.py", IA_TASK_KINDS)):
        fins = set(re.findall(r'f"\{(?:tarefa\.)?tipo\}\.([a-z_]+)"', textos[arquivo]))
        assert fins, arquivo
        acoes |= {f"{tipo}.{fim}" for tipo in tipos for fim in fins}
    # `f"preparacao.foto_{situacao}"`, na limpeza.
    return acoes | {"preparacao.foto_expirada", "preparacao.foto_apagada"}


def test_a_tela_conhece_todas_as_acoes() -> None:
    """A lista do frontend, por grupo, é a do código (AV6). Os nomes, o teste dos dicionários confere."""
    lista = Path(__file__).resolve().parents[2] / "frontend" / "src" / "acoes-da-auditoria.json"
    da_tela: dict[str, list[str]] = json.loads(lista.read_text(encoding="utf-8"))
    todas = [acao for acoes in da_tela.values() for acao in acoes]
    assert len(todas) == len(set(todas))
    # A trilha do dojo saiu na etapa 3b; as consultas antigas continuam nos registros.
    assert set(todas) == _acoes_do_codigo() | {"auditoria.consultada"}
    for grupo, prefixos in PREFIXOS.items():
        assert {acao.split(".")[0] for acao in da_tela[grupo]} <= set(prefixos), grupo


@pytest.mark.postgres
def test_mostra_todos_os_dojos_e_o_que_nao_tem_dojo(cen: Cenario) -> None:
    m, admin, a, b = cen.mundo, cen.admin, cen.a, cen.b
    m.sql("INSERT INTO app.auditoria (acao) VALUES ('video.expirado')")
    assert admin.post(f"/admin/usuarios/{a.kendoca.id}/suspender", {"motivo": "seguranca"}).status_code == 200
    registros = _lista(admin)
    assert {a.id, b.id, None} <= {registro["dojo_id"] for registro in registros}
    [suspensao] = [r for r in registros if r["acao"] == "plataforma.conta_suspensa"]
    assert suspensao | {"id": None, "em": None} == {
        "id": None,
        "em": None,
        "acao": "plataforma.conta_suspensa",
        "ator_id": str(admin.id),
        "ator_nome": "Admin",
        "dojo_id": None,
        "dojo_nome": None,
        "alvo_tipo": "usuario",
        "alvo_id": str(a.kendoca.id),
        "alvo_nome": "Kendocaa",
    }
    assert {r["dojo_nome"] for r in registros if r["dojo_id"] == a.id} == {"Dojo a"}
    # O alvo que não é conta nem perfil fica só com o tipo e o ID; sem autor, o nome é nulo.
    assert all(r["alvo_nome"] is None for r in registros if r["alvo_tipo"] != "usuario")
    assert any(r["ator_id"] is None and r["ator_nome"] is None for r in registros)
    # Sem e-mail (AU4).
    assert "@" not in _trilha(admin, limite=100).text
    # Cada consulta fica registrada, sem os filtros (AU7).
    consultas = m.sql(
        "SELECT ator_id, dojo_id, alvo_tipo, alvo_id FROM app.auditoria WHERE acao = 'plataforma.auditoria_consultada'"
    )
    assert consultas == [(admin.id, None, "auditoria", None)] * 2


@pytest.mark.postgres
def test_filtros(cen: Cenario) -> None:
    m, admin, a = cen.mundo, cen.admin, cen.a
    m.sql(
        "INSERT INTO app.auditoria (acao, ator_id, em) VALUES ('ia-ficha.solicitada', :u, '2026-01-10T10:00:00Z'), "
        "('laboratorio.fonte_criada', :u, '2026-01-11T10:00:00Z')",
        u=a.gestor.id,
    )
    assert admin.post(f"/admin/usuarios/{a.kendoca.id}/suspender", {"motivo": "seguranca"}).status_code == 200

    assert {r["dojo_id"] for r in _lista(admin, dojo_id=a.id)} == {a.id}
    assert {r["dojo_id"] for r in _lista(admin, sem_dojo=True)} == {None}
    assert _lista(admin, dojo_id=a.id, sem_dojo=True) == _lista(admin, dojo_id=str(uuid.uuid4())) == []

    todas = _acoes(_lista(admin))
    for grupo, prefixos in PREFIXOS.items():
        esperadas = {acao for acao in todas if acao.split(".")[0] in prefixos}
        assert _acoes(_lista(admin, grupo=grupo)) == esperadas, grupo
    assert _acoes(_lista(admin, grupo="laboratorio")) == {"laboratorio.fonte_criada"}
    assert _acoes(_lista(admin, acao="ia-ficha.solicitada")) == {"ia-ficha.solicitada"}
    assert _lista(admin, acao="ia-ficha.solicitada", grupo="acesso") == []

    # `desde` inclui o instante; `ate`, não.
    janeiro = {"desde": "2026-01-10T10:00:00Z", "ate": "2026-01-11T10:00:00Z"}
    assert _acoes(_lista(admin, **janeiro)) == {"ia-ficha.solicitada"}

    # A pessoa: o que ela fez e o que foi feito na conta dela (AU6).
    da_pessoa = _lista(admin, pessoa_id=str(a.kendoca.id))
    assert {"identidade.login_aceito", "plataforma.conta_suspensa"} <= _acoes(da_pessoa)
    eu = str(a.kendoca.id)
    assert all(r["ator_id"] == eu or (r["alvo_tipo"], r["alvo_id"]) == ("usuario", eu) for r in da_pessoa)

    for invalido in (
        {"limite": 0},
        {"limite": 101},
        {"grupo": "outro"},
        {"acao": "Ação livre"},
        {"dojo_id": "x"},
        {"pessoa_id": "x"},
        {"desde": "ontem"},
    ):
        assert _codigo(_trilha(admin, **invalido)) == "entrada-invalida"


@pytest.mark.postgres
def test_paginas_sem_repetir_nem_pular(cen: Cenario) -> None:
    m, admin = cen.mundo, cen.admin
    # Mesmo instante: o ID desempata.
    m.sql(
        "INSERT INTO app.auditoria (acao, em) SELECT 'video.expirado', '2026-01-01T00:00:00Z' FROM generate_series(1, 7)"
    )
    todas = [r["id"] for r in _lista(admin, acao="video.expirado")]
    assert len(todas) == 7
    vistas: list[str] = []
    pagina: dict[str, Any] = {"limite": 3}
    while lote := _lista(admin, acao="video.expirado", **pagina):
        vistas += [r["id"] for r in lote]
        pagina |= {"antes": lote[-1]["em"], "antes_id": lote[-1]["id"]}
    assert vistas == todas
    assert _lista(admin, acao="video.expirado", antes="2026-01-01T00:00:00Z") == []
    # Da mais nova para a mais antiga.
    instantes = [r["em"] for r in _lista(admin)]
    assert instantes == sorted(instantes, reverse=True)


@pytest.mark.postgres
def test_so_o_administrador(cen: Cenario) -> None:
    m, a = cen.mundo, cen.a
    for quem in (a.gestor, a.professor, a.kendoca, cen.fora):
        assert _codigo(_trilha(quem)) == "sem-permissao"
        assert _codigo(_trilha(quem, dojo_id=a.id)) == "sem-permissao"
    negados = m.sql("SELECT ator_id FROM app.auditoria WHERE acao = 'acesso.negado' AND alvo_tipo = 'auditoria'")
    assert len(negados) == 8
    assert m.cliente().get(f"{V1}/admin/auditoria").status_code == 401
    # A trilha do dojo saiu da API (AU2 e AV1): nem o gestor nem o administrador a encontram.
    for quem in (a.gestor, cen.admin):
        assert quem.get(f"/dojos/{a.id}/auditoria").status_code == 404
