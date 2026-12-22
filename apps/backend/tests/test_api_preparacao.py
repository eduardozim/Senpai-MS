"""Preparação física do app SenpAI Mobile: consentimento pessoal e backup na nuvem (A2, Senpai_Mobile_Android#2; ADR 0012).

Usa o cenário das análises (dois dojos, kendocas, professor e gestor). Contas e documentos são sintéticos.
"""

from __future__ import annotations

import json
import threading
import uuid
from collections.abc import Iterator
from dataclasses import replace
from datetime import date
from typing import Any

import httpx
import pyotp
import pytest
import test_api_analises
from fastapi.testclient import TestClient
from test_api_analises import _trabalhador
from test_api_conta import _baixar, _dados
from test_api_dojos import SENHA, V1, Mundo, Pessoa, _codigo
from test_api_midia import Midia
from test_api_privacidade import _nova_janela

from senpai_backend.privacidade import pessoal, termos
from senpai_backend.privacidade.termos import VERSAO, VERSAO_PREPARACAO

pytestmark = pytest.mark.postgres

mundo = test_api_analises.mundo
cen = test_api_analises.cen

CAMINHO = "/me/preparacao/backup"
PRIMEIRO = {"If-None-Match": "*"}
MOVEL = {"X-Senpai-Cliente": "senpai-mobile"}


def _documento(n: int = 1) -> dict[str, Any]:
    return {"formato": "senpai.treino", "schemaVersion": 1, "exportadoEm": f"2026-12-21T10:00:0{n}Z", "fichas": [n]}


def _put(pessoa: Pessoa, corpo: Any, headers: dict[str, str] | None = None, **kwargs: Any) -> httpx.Response:
    if "content" not in kwargs:
        kwargs["json"] = corpo
    return pessoa.client.put(V1 + CAMINHO, headers=headers, **kwargs)


def _se(versao: str) -> dict[str, str]:
    return {"If-Match": f'"{versao}"'}


def _conceder(pessoa: Pessoa, versao: str = VERSAO_PREPARACAO) -> httpx.Response:
    return pessoa.post("/me/consentimentos", {"finalidade": "preparacao-ia", "versao_termo": versao})


def _acoes(m: Mundo, alvo: uuid.UUID) -> list[str]:
    return [a for (a,) in m.sql("SELECT acao FROM app.auditoria WHERE alvo_id = :a ORDER BY em, id", a=alvo)]


def _menor(m: Mundo, pessoa: Pessoa) -> None:
    """A pessoa passa a ter 15 anos (correção direta no banco, só para o teste)."""
    hoje = m.relogio.agora.date()
    m.sql("UPDATE app.usuario SET data_nascimento = :d WHERE id = :u", d=date(hoje.year - 15, 1, 1), u=pessoa.id)


# --- Termo -------------------------------------------------------------------------------------------------------


def test_termo_da_preparacao(mundo: Mundo) -> None:
    termos_ = mundo.cliente().get(f"{V1}/termos").json()
    [termo] = [t for t in termos_ if t["chave"] == "preparacao-ia"]
    assert (termo["publico"], termo["versao"], termo["rascunho"]) == ("titular", VERSAO_PREPARACAO, True)
    assert VERSAO_PREPARACAO != VERSAO  # versão própria: os outros termos não mudam
    assert "foto da ficha" in termo["texto"] and "restrições" in termo["texto"]


# --- Consentimentos pessoais -------------------------------------------------------------------------------------


def test_consentimentos_pessoais(cen: Midia, monkeypatch: pytest.MonkeyPatch) -> None:
    m, k, outro, dojo = cen.mundo, cen.a.kendoca, cen.kendoca2, cen.a.id
    assert k.get("/me/consentimentos").json() == []

    # Conceder; de novo na mesma versão devolve o mesmo.
    r = _conceder(k)
    assert r.status_code == 201, r.text
    primeiro = r.json()
    assert (primeiro["finalidade"], primeiro["versao_termo"], primeiro["revogado_em"]) == (
        "preparacao-ia",
        VERSAO_PREPARACAO,
        None,
    )
    r = _conceder(k)
    assert (r.status_code, r.json()["id"]) == (200, primeiro["id"])
    assert _codigo(_conceder(k, VERSAO)) == "termo-desatualizado"
    # Só a finalidade pessoal; as de dojo seguem pelas rotas do dojo.
    assert _codigo(k.post("/me/consentimentos", {"finalidade": "servico", "versao_termo": VERSAO})) == (
        "entrada-invalida"
    )
    # O pessoal não aparece no dojo, e o do dojo não aparece aqui.
    assert k.post(f"/dojos/{dojo}/consentimentos", {"finalidade": "treino", "versao_termo": VERSAO}).status_code == 201
    assert [c["finalidade"] for c in k.get(f"/dojos/{dojo}/consentimentos").json()] == ["treino"]
    assert [c["id"] for c in k.get("/me/consentimentos").json()] == [primeiro["id"]]

    # Outra pessoa não vê nem revoga.
    assert outro.get("/me/consentimentos").json() == []
    assert _codigo(outro.delete(f"/me/consentimentos/{primeiro['id']}")) == "nao-encontrado"
    assert _codigo(outro.delete(f"/me/consentimentos/{uuid.uuid4()}")) == "nao-encontrado"
    assert "acesso.negado" in _acoes(m, uuid.UUID(primeiro["id"]))

    # Termo novo: conceder na versão nova revoga o vigente e cria outro.
    atual = termos.vigente("preparacao-ia", "titular")
    monkeypatch.setitem(termos._VIGENTES, ("preparacao-ia", "titular"), replace(atual, versao="v2"))
    r = _conceder(k, "v2")
    assert r.status_code == 201, r.text
    segundo = r.json()
    lista = k.get("/me/consentimentos").json()
    assert {(c["id"], c["revogado_em"] is None) for c in lista} == {(primeiro["id"], False), (segundo["id"], True)}

    # Revogar; de novo, já encerrado.
    assert k.delete(f"/me/consentimentos/{segundo['id']}").status_code == 204
    assert _codigo(k.delete(f"/me/consentimentos/{segundo['id']}")) == "consentimento-encerrado"
    assert _acoes(m, uuid.UUID(segundo["id"])) == ["consentimento.concedido", "consentimento.revogado"]
    # A auditoria não leva o e-mail.
    assert not m.sql("SELECT 1 FROM app.auditoria WHERE acao LIKE '%' || :e || '%'", e=k.email)


def test_consentimento_concorrente(cen: Midia, monkeypatch: pytest.MonkeyPatch) -> None:
    """Outro pedido concedeu ao mesmo tempo: o índice único recusa o segundo vigente."""
    k = cen.a.kendoca
    assert _conceder(k).status_code == 201
    monkeypatch.setattr(pessoal, "vigente_pessoal", lambda *_: None)
    assert _codigo(_conceder(k)) == "consentimento-conflito"
    assert len(k.get("/me/consentimentos").json()) == 1


def test_menor_nao_concede_nem_grava(cen: Midia) -> None:
    m, k = cen.mundo, cen.a.kendoca
    r = _conceder(k)
    assert r.status_code == 201
    _menor(m, k)
    assert _codigo(_conceder(k)) == "consentimento-do-responsavel"
    assert _codigo(k.delete(f"/me/consentimentos/{r.json()['id']}")) == "consentimento-do-responsavel"
    assert _codigo(_put(k, {"documento": _documento()}, PRIMEIRO)) == "consentimento-do-responsavel"
    assert len(k.get("/me/consentimentos").json()) == 1
    assert _codigo(k.get(CAMINHO)) == "nao-encontrado"


# --- Backup ------------------------------------------------------------------------------------------------------


def test_backup_com_versao(cen: Midia) -> None:
    m, k, outro = cen.mundo, cen.a.kendoca, cen.kendoca2
    assert _codigo(k.get(f"{CAMINHO}/versao")) == "nao-encontrado"
    assert _codigo(k.get(CAMINHO)) == "nao-encontrado"
    assert _codigo(_put(k, {"documento": _documento()})) == "versao-ausente"
    assert _codigo(_put(k, {"documento": _documento()}, {"If-None-Match": '"1"'})) == "versao-ausente"

    # Primeiro envio.
    r = _put(k, {"documento": _documento(1)}, PRIMEIRO)
    assert r.status_code == 201, r.text
    assert r.json()["versao"] == "1" and r.headers["etag"] == '"1"' and r.headers["cache-control"] == "no-store"
    assert r.json()["tamanho_bytes"] == len(r.request.content)  # o corpo como chegou
    r = k.get(f"{CAMINHO}/versao")
    assert (r.json()["versao"], r.headers["etag"], r.headers["cache-control"]) == ("1", '"1"', "no-store")
    assert "documento" not in r.json()
    r = k.get(CAMINHO)
    assert (r.json()["documento"], r.headers["etag"]) == (_documento(1), '"1"')

    # Com a versão certa, sobe; com a antiga ou sem existir, 412.
    r = _put(k, {"documento": _documento(2)}, _se("1"))
    assert (r.status_code, r.json()["versao"]) == (200, "2")
    assert _codigo(_put(k, {"documento": _documento(3)}, _se("1"))) == "versao-divergente"
    assert _codigo(_put(k, {"documento": _documento(3)}, PRIMEIRO)) == "versao-divergente"
    assert _codigo(_put(k, {"documento": _documento(3)}, {"If-Match": 'W/"2"'})) == "versao-divergente"
    assert _codigo(_put(k, {"documento": _documento(3)}, {"If-Match": "*"})) == "versao-divergente"
    assert _codigo(_put(outro, {"documento": _documento(3)}, _se("2"))) == "versao-divergente"
    assert k.get(CAMINHO).json()["documento"] == _documento(2)

    # Formato: o documento precisa ser um senpai.treino da versão 1; o corpo, só `documento`.
    invalidos = (
        {**_documento(), "formato": "outro"},
        {**_documento(), "schemaVersion": 2},
        {**_documento(), "schemaVersion": True},
        [1, 2],
    )
    for documento in invalidos:
        assert _codigo(_put(k, {"documento": documento}, _se("2"))) == "documento-invalido", documento
    for corpo in ({"documento": _documento(), "extra": 1}, [_documento()], {}):
        assert _codigo(_put(k, corpo, _se("2"))) == "entrada-invalida", corpo
    for bruto in (b"{nao e json", b"\xff\xfe"):
        assert _codigo(_put(k, None, _se("2"), content=bruto)) == "entrada-invalida"

    # Cada pessoa só vê o próprio; a auditoria registra a gravação, sem o conteúdo.
    assert _codigo(outro.get(CAMINHO)) == "nao-encontrado"
    assert _acoes(m, k.id).count("preparacao.backup_gravado") == 2
    [(versao, tamanho, resumo)] = m.sql(
        "SELECT versao, tamanho_bytes, sha256 FROM app.preparacao_backup WHERE usuario_id = :u", u=k.id
    )
    assert versao == 2 and tamanho > 0 and len(resumo) == 64


def test_backup_grande(cen: Midia) -> None:
    m, k = cen.mundo, cen.a.kendoca
    m.app.state.config = replace(m.app.state.config, backup_max_mb=1)
    grande = {"documento": {**_documento(), "fichas": ["a" * (1024 * 1024)]}}
    assert _codigo(_put(k, grande, PRIMEIRO)) == "objeto-grande"
    # Sem Content-Length (envio em partes): o limite vale durante a leitura.
    bruto = json.dumps(grande).encode()

    def partes() -> Iterator[bytes]:
        for inicio in range(0, len(bruto), 65536):
            yield bruto[inicio : inicio + 65536]

    assert _codigo(_put(k, None, PRIMEIRO, content=partes())) == "objeto-grande"
    assert _codigo(k.get(CAMINHO)) == "nao-encontrado"
    assert _put(k, {"documento": _documento()}, PRIMEIRO).status_code == 201


def test_backup_concorrente(cen: Midia) -> None:
    """Dois aparelhos gravam a partir da mesma versão: um consegue, o outro recebe 412."""
    m, k = cen.mundo, cen.a.kendoca
    assert _put(k, {"documento": _documento(1)}, PRIMEIRO).status_code == 201
    clientes = []
    for _ in range(2):
        c = m.cliente()
        c.cookies = type(k.client.cookies)(k.client.cookies)  # httpx2 ou httpx, o que o TestClient usar
        clientes.append(c)
    largada = threading.Barrier(2)
    status: list[int] = []

    def gravar(c: TestClient, n: int) -> None:
        largada.wait()
        status.append(c.put(V1 + CAMINHO, json={"documento": _documento(n)}, headers=_se("1")).status_code)

    linhas = [threading.Thread(target=gravar, args=(c, n)) for n, c in enumerate(clientes, start=2)]
    for linha in linhas:
        linha.start()
    for linha in linhas:
        linha.join()
    assert sorted(status) == [200, 412]
    assert k.get(f"{CAMINHO}/versao").json()["versao"] == "2"


def test_backup_pelo_app(cen: Midia) -> None:
    """O app usa Authorization: Bearer (A1), sem cookie e sem Origin."""
    m = cen.mundo
    m.app.state.config = replace(m.app.state.config, cliente_mobile=True)
    c = m.cliente()
    del c.headers["Origin"]
    email = "app@example.org"
    corpo = {"email": email, "nome": "App", "senha": SENHA, "data_nascimento": "1990-01-01"}
    _nova_janela(m)  # o cenário já gastou quase todas as contas da janela do IP
    assert c.post(f"{V1}/auth/cadastro", json=corpo).status_code == 202
    assert c.post(f"{V1}/auth/email/confirmar", json={"token": m.token(email)}).status_code == 200
    r = c.post(f"{V1}/auth/login", json={"email": email, "senha": SENHA}, headers=MOVEL)
    pre = {**MOVEL, "Authorization": f"Bearer {r.json()['token']}"}
    segredo = c.post(f"{V1}/auth/mfa/configurar", headers=pre).json()["segredo"]
    r = c.post(f"{V1}/auth/mfa/ativar", json={"codigo": pyotp.TOTP(segredo).at(m.relogio.agora)}, headers=pre)
    assert r.status_code == 200, r.text
    app = {**MOVEL, "Authorization": f"Bearer {r.json()['token']}"}
    assert not c.cookies

    r = c.post(
        f"{V1}/me/consentimentos", json={"finalidade": "preparacao-ia", "versao_termo": VERSAO_PREPARACAO}, headers=app
    )
    assert r.status_code == 201, r.text
    r = c.put(V1 + CAMINHO, json={"documento": _documento()}, headers={**app, **PRIMEIRO})
    assert r.status_code == 201, r.text
    r = c.put(V1 + CAMINHO, json={"documento": _documento(2)}, headers={**app, **_se("1")})
    assert (r.status_code, r.json()["versao"]) == (200, "2")
    assert c.get(V1 + CAMINHO, headers=app).json()["documento"] == _documento(2)
    assert _codigo(c.get(V1 + CAMINHO)) == "nao-autenticado"


# --- LGPD --------------------------------------------------------------------------------------------------------


def test_exportacao(cen: Midia) -> None:
    m, k, outro = cen.mundo, cen.a.kendoca, cen.kendoca2
    consentimento = _conceder(k).json()["id"]
    assert _put(k, {"documento": _documento(1)}, PRIMEIRO).status_code == 201
    assert _put(outro, {"documento": _documento(9)}, PRIMEIRO).status_code == 201

    r = k.post("/me/exportacao", {})
    assert r.status_code == 202, r.text
    assert _trabalhador(m).executar_uma()
    zf = _baixar(k, f"/me/exportacoes/{r.json()['id']}/url")
    [backup] = _dados(zf, "preparacao_backup")
    assert (backup["usuario_id"], backup["versao"], backup["documento"]) == (str(k.id), 1, _documento(1))
    assert consentimento in {c["id"] for c in _dados(zf, "consentimentos")}
    # O do outro não entra. A exclusão do titular está em test_rls.py (test_preparacao_pessoal).
    assert all(b["usuario_id"] == str(k.id) for b in _dados(zf, "preparacao_backup"))
