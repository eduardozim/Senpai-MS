"""Validade do MFA por navegador e o prazo configurável (#316; decisões MV1 a MV7). Contas e dados são sintéticos."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from typing import Any

import httpx
import pytest
import test_api_dojos
from fastapi.testclient import TestClient
from sqlalchemy import text
from test_api_dojos import SENHA, V1, Mundo, Pessoa, _codigo
from test_api_privacidade import _conceder_pelo, _menor_com_responsavel, _nova_janela, _revogar_pelo
from test_celulares import App
from test_mfa_reiniciar import ComMfa, _com_mfa, _login, _reiniciar, _totp

pytestmark = pytest.mark.postgres

mundo = test_api_dojos.mundo
CONFIG = "/admin/configuracoes"
HORA = timedelta(hours=1)
SEGUNDO = timedelta(seconds=1)


def _entrar(c: TestClient, email: str, senha: str = SENHA) -> dict[str, Any]:
    r = c.post(f"{V1}/auth/login", json={"email": email, "senha": senha})
    assert r.status_code == 200, r.text
    corpo: dict[str, Any] = r.json()
    return corpo


def _etapa(c: TestClient, conta: ComMfa) -> str:
    etapa: str = _entrar(c, conta.pessoa.email)["etapa"]
    return etapa


def _verificar(c: TestClient, codigo: str, lembrar: bool = True) -> httpx.Response:
    r = c.post(f"{V1}/auth/mfa/verificar", json={"codigo": codigo, "lembrar": lembrar})
    assert r.status_code == 200, r.text
    return r


def _navegador(m: Mundo, conta: ComMfa) -> TestClient:
    """Um navegador em que a pessoa acabou de conferir o código e pediu para não perguntar de novo."""
    c = m.cliente()
    assert _etapa(c, conta) == "verificar_mfa"
    _verificar(c, _totp(m, conta.segredo))
    return c


def _administrador(m: Mundo) -> ComMfa:
    conta = _com_mfa(m, "admin")
    m.sql("INSERT INTO app.administrador_plataforma (usuario_id) VALUES (:u)", u=conta.pessoa.id)
    return conta


def _mudar(m: Mundo, admin: ComMfa, horas: int, **outros: str) -> httpx.Response:
    corpo = {"validade_mfa_h": horas, "senha": SENHA, "codigo": _totp(m, admin.segredo), **outros}
    return admin.pessoa.client.put(V1 + CONFIG, json=corpo)


def test_no_prazo_so_a_senha_e_depois_o_codigo_de_novo(mundo: Mundo) -> None:
    conta = _com_mfa(mundo, "kendoca")
    c = mundo.cliente()
    assert _entrar(c, conta.pessoa.email) == {"etapa": "verificar_mfa", "validade_mfa_h": 24}
    r = _verificar(c, _totp(mundo, conta.segredo))
    [cookie] = [v for v in r.headers.get_list("set-cookie") if v.startswith("senpai_navegador=")]
    for parte in ("HttpOnly", "Secure", "SameSite=strict", "Path=/api/v1/auth", "Max-Age=604800"):
        assert parte in cookie
    token = c.cookies["senpai_navegador"]
    assert mundo.sql("SELECT count(*) FROM app.navegador_confirmado WHERE token_sha256 = :t", t=token) == [(0,)]

    # A sessão cai por inatividade; o código, não. Sair também não o encerra.
    mundo.relogio.agora += 2 * HORA
    assert _codigo(c.get(f"{V1}/me")) == "sessao-expirada"
    assert _entrar(c, conta.pessoa.email) == {"etapa": "concluido"}
    assert c.get(f"{V1}/me").status_code == 200
    assert c.post(f"{V1}/auth/logout").status_code == 204
    assert mundo.sql("SELECT fator FROM app.sessao_usuario ORDER BY criada_em DESC LIMIT 1") == [("navegador",)]
    acoes = [a for (a,) in mundo.sql("SELECT acao FROM app.auditoria WHERE alvo_id = :u", u=conta.pessoa.id)]
    assert acoes.count("identidade.login_navegador_confirmado") == 1

    # O login no prazo não o renova: 24 horas depois do código, ele é pedido de novo.
    mundo.relogio.agora += 22 * HORA - SEGUNDO
    assert _etapa(c, conta) == "concluido"
    mundo.relogio.agora += SEGUNDO
    assert _etapa(c, conta) == "verificar_mfa"


def test_a_senha_continua_obrigatoria(mundo: Mundo) -> None:
    conta = _com_mfa(mundo, "kendoca")
    c = _navegador(mundo, conta)
    r = c.post(f"{V1}/auth/login", json={"email": conta.pessoa.email, "senha": SENHA + "x"})
    assert (r.status_code, _codigo(r)) == (401, "credenciais-invalidas")


def test_vale_so_no_navegador_e_na_conta_que_confirmou(mundo: Mundo) -> None:
    conta, outra = _com_mfa(mundo, "kendoca"), _com_mfa(mundo, "outra")
    c = _navegador(mundo, conta)
    assert _login(mundo, conta.pessoa.email)[1] == "verificar_mfa"
    assert _etapa(c, outra) == "verificar_mfa"
    assert _etapa(c, conta) == "concluido"
    outro = mundo.cliente()
    outro.cookies.set("senpai_navegador", "inventado")
    assert _etapa(outro, conta) == "verificar_mfa"


def test_desmarcado_ou_com_codigo_de_recuperacao_nao_vale(mundo: Mundo) -> None:
    conta = _com_mfa(mundo, "kendoca")
    c = mundo.cliente()
    _etapa(c, conta)
    _verificar(c, _totp(mundo, conta.segredo), lembrar=False)
    assert _etapa(c, conta) == "verificar_mfa"
    _verificar(c, conta.codigos[0])
    assert "senpai_navegador" not in c.cookies
    assert _etapa(c, conta) == "verificar_mfa"


def test_desmarcar_encerra_a_confirmacao_anterior(mundo: Mundo) -> None:
    conta = _com_mfa(mundo, "kendoca")
    c = _navegador(mundo, conta)
    antigo = c.cookies["senpai_navegador"]
    mundo.relogio.agora += 24 * HORA
    assert _etapa(c, conta) == "verificar_mfa"
    _verificar(c, _totp(mundo, conta.segredo), lembrar=False)
    assert "senpai_navegador" not in c.cookies
    # O token antigo não volta a valer nem com um prazo maior.
    mundo.sql("UPDATE app.ajuste_identidade SET validade_mfa_h = 168")
    copia = mundo.cliente()
    copia.cookies.set("senpai_navegador", antigo)
    assert _etapa(copia, conta) == "verificar_mfa"


def test_ativar_o_mfa_tambem_confirma(mundo: Mundo) -> None:
    conta = _com_mfa(mundo, "kendoca")
    assert _reiniciar(conta.pessoa, _totp(mundo, conta.segredo)).status_code == 204
    c = mundo.cliente()
    assert _entrar(c, conta.pessoa.email) == {"etapa": "configurar_mfa", "validade_mfa_h": 24}
    segredo = c.post(f"{V1}/auth/mfa/configurar").json()["segredo"]
    corpo = {"codigo": _totp(mundo, segredo), "lembrar": True}
    assert c.post(f"{V1}/auth/mfa/ativar", json=corpo).status_code == 200
    assert _etapa(c, conta) == "concluido"


def test_reiniciar_o_mfa_encerra(mundo: Mundo) -> None:
    conta = _com_mfa(mundo, "kendoca")
    c = _navegador(mundo, conta)
    assert _reiniciar(conta.pessoa, _totp(mundo, conta.segredo)).status_code == 204
    assert _etapa(c, conta) == "configurar_mfa"
    assert mundo.sql("SELECT count(*) FROM app.navegador_confirmado WHERE encerrado_em IS NULL") == [(0,)]


def test_redefinir_a_senha_encerra(mundo: Mundo) -> None:
    conta = _com_mfa(mundo, "kendoca")
    c = _navegador(mundo, conta)
    email = conta.pessoa.email
    nova = "outra frase bem comprida 42"
    assert c.post(f"{V1}/auth/recuperacao", json={"email": email}).status_code == 202
    corpo = {"token": mundo.token(email), "nova_senha": nova}
    assert c.post(f"{V1}/auth/recuperacao/concluir", json=corpo).status_code < 300
    assert _entrar(c, email, nova)["etapa"] == "verificar_mfa"


def test_suspender_encerra_mesmo_depois_de_reativar(mundo: Mundo) -> None:
    admin, conta = _administrador(mundo), _com_mfa(mundo, "kendoca")
    c = _navegador(mundo, conta)
    alvo = f"/admin/usuarios/{conta.pessoa.id}"
    assert admin.pessoa.post(f"{alvo}/suspender", {"motivo": "seguranca"}).status_code == 200
    assert admin.pessoa.post(f"{alvo}/reativar").status_code == 200
    assert _etapa(c, conta) == "verificar_mfa"


def test_pedir_a_exclusao_exige_o_codigo_e_encerra(mundo: Mundo) -> None:
    """MV7: na sessão aberta sem o código, ele continua exigido."""
    conta = _com_mfa(mundo, "kendoca")
    c = _navegador(mundo, conta)
    assert _etapa(c, conta) == "concluido"
    pessoa = Pessoa(c, conta.pessoa.id, conta.pessoa.email)
    assert _codigo(pessoa.post("/me/exclusao", {"senha": SENHA, "codigo": "000000"})) == "reautenticacao-invalida"
    assert _codigo(_reiniciar(pessoa, "000000")) == "reautenticacao-invalida"
    r = pessoa.post("/me/exclusao", {"senha": SENHA, "codigo": _totp(mundo, conta.segredo)})
    assert r.status_code == 202, r.text
    assert mundo.sql("SELECT count(*) FROM app.navegador_confirmado WHERE encerrado_em IS NULL") == [(0,)]


def test_o_app_nao_usa_a_validade(mundo: Mundo) -> None:
    conta = _com_mfa(mundo, "kendoca")
    mundo.app.state.config = replace(mundo.app.state.config, cliente_mobile=True)
    app = App(mundo, conta).senha()
    r = app.chamar("POST", "/auth/mfa/verificar", {"codigo": _totp(mundo, conta.segredo), "lembrar": True})
    assert r.status_code == 200 and "set-cookie" not in r.headers
    assert set(r.json()) == {"status", "token"}
    assert mundo.sql("SELECT count(*) FROM app.navegador_confirmado") == [(0,)]
    # O cookie de um navegador também não serve ao app.
    token = _navegador(mundo, conta).cookies["senpai_navegador"]
    movel = {"X-Senpai-Cliente": "senpai-mobile", "Cookie": f"senpai_navegador={token}"}
    corpo = {"email": conta.pessoa.email, "senha": SENHA}
    r = app.client.post(f"{V1}/auth/login", json=corpo, headers=movel)
    assert r.json()["etapa"] == "verificar_mfa" and "validade_mfa_h" not in r.json()


def test_o_prazo_novo_vale_na_hora(mundo: Mundo) -> None:
    admin, conta = _administrador(mundo), _com_mfa(mundo, "kendoca")
    assert admin.pessoa.get(CONFIG).json() == {"validade_mfa_h": 24, "alterado_em": None}
    c = _navegador(mundo, conta)
    # `_totp` anda 30 s a cada código: 40 minutos cabem com folga na sessão do administrador.
    mundo.relogio.agora += timedelta(minutes=40)
    r = _mudar(mundo, admin, 48)
    assert r.status_code == 200, r.text
    assert r.json()["validade_mfa_h"] == 48 and r.json()["alterado_em"] is not None
    assert admin.pessoa.get(CONFIG).json() == r.json()
    assert _mudar(mundo, admin, 48).json() == r.json()  # repetir não muda nada
    # Zero: pede sempre, e a tela nem oferece a opção.
    assert _mudar(mundo, admin, 0).status_code == 200
    assert _entrar(c, conta.pessoa.email) == {"etapa": "verificar_mfa", "validade_mfa_h": 0}
    _verificar(c, _totp(mundo, conta.segredo))
    assert _etapa(c, conta) == "verificar_mfa"
    trilha = mundo.sql(
        "SELECT alvo_tipo, ator_id FROM app.auditoria WHERE acao = 'plataforma.validade_mfa_alterada' ORDER BY em, id"
    )
    assert trilha == [("validade_mfa_48h", admin.pessoa.id), ("validade_mfa_0h", admin.pessoa.id)]


def test_aumentar_e_diminuir_alcancam_o_que_ja_foi_confirmado(mundo: Mundo) -> None:
    conta = _com_mfa(mundo, "kendoca")
    c = _navegador(mundo, conta)
    mundo.relogio.agora += 30 * HORA
    assert _etapa(c, conta) == "verificar_mfa"
    mundo.sql("UPDATE app.ajuste_identidade SET validade_mfa_h = 48")
    assert _etapa(c, conta) == "concluido"
    mundo.sql("UPDATE app.ajuste_identidade SET validade_mfa_h = 29")
    assert _etapa(c, conta) == "verificar_mfa"


@pytest.mark.parametrize("horas", [-1, 169, "x", None])
def test_prazo_fora_do_limite(mundo: Mundo, horas: Any) -> None:
    admin = _administrador(mundo)
    assert _codigo(_mudar(mundo, admin, horas)) == "entrada-invalida"


def test_mudar_o_prazo_exige_senha_codigo_e_administrador(mundo: Mundo) -> None:
    admin, conta = _administrador(mundo), _com_mfa(mundo, "kendoca")
    for errado in ({"senha": SENHA + "x"}, {"codigo": "000000"}):
        r = _mudar(mundo, admin, 72, **errado)
        assert (r.status_code, _codigo(r)) == (403, "reautenticacao-invalida")
    # Quem não administra é recusado antes: o código dela não é gasto nem conferido.
    assert _codigo(conta.pessoa.get(CONFIG)) == "sem-permissao"
    assert _codigo(_mudar(mundo, conta, 72)) == "sem-permissao"
    assert mundo.sql("SELECT validade_mfa_h FROM app.ajuste_identidade") == [(24,)]


def test_o_banco_so_deixa_o_administrador_mudar(mundo: Mundo) -> None:
    conta = _com_mfa(mundo, "kendoca")
    with mundo.app.state.sessoes() as db:
        db.execute(text("SELECT set_config('senpai.usuario_id', :u, true)"), {"u": str(conta.pessoa.id)})
        assert db.execute(text("UPDATE app.ajuste_identidade SET validade_mfa_h = 168")).rowcount == 0
        db.rollback()


def test_menor_sem_o_servico_perde_a_confirmacao(mundo: Mundo) -> None:
    _nova_janela(mundo)
    responsavel = mundo.pessoa("responsavel")
    dojo = test_api_dojos._dojo(mundo, mundo.pessoa("admin", admin=True), "a")
    menor: Pessoa = _menor_com_responsavel(mundo, "menor", responsavel).pessoa
    mundo.convidar(dojo.gestor, dojo.id, menor, "kendoca")
    mundo.sql(
        "INSERT INTO app.navegador_confirmado (usuario_id, token_sha256, confirmado_em) "
        "VALUES (:u, repeat('a', 64), now())",
        u=menor.id,
    )
    r = _conceder_pelo(responsavel, menor, dojo.id, "servico")
    assert r.status_code == 201, r.text
    assert _revogar_pelo(responsavel, menor, dojo.id, r.json()["id"]).status_code == 204
    assert mundo.sql("SELECT encerrado_em IS NOT NULL FROM app.navegador_confirmado") == [(True,)]
