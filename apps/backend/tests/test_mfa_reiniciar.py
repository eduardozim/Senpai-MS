"""Reinício do MFA pela própria pessoa, pelo administrador e pela linha de comando (MFA-2, #164; decisões D1 e D2).

O cenário dos dojos (F06-04): dois dojos, cada um com gestor, professor e kendoca, mais o administrador da plataforma
e uma conta sem vínculo. Contas e dados são sintéticos.
"""

from __future__ import annotations

import base64
import os
import uuid
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

import httpx
import pyotp
import pytest
import test_api_dojos
from fastapi.testclient import TestClient
from test_api_dojos import SENHA, V1, Cenario, Mundo, Pessoa, _codigo

from senpai_backend import cli
from senpai_backend.identidade import mfa
from senpai_backend.identidade.chaves import CHAVE_ENV
from senpai_backend.identidade.config import APP_URL_ENV, EMAIL_DIR_ENV

pytestmark = pytest.mark.postgres

mundo = test_api_dojos.mundo
cen = test_api_dojos.cen


@dataclass
class ComMfa:
    pessoa: Pessoa
    segredo: str
    codigos: list[str]


def _com_mfa(m: Mundo, apelido: str) -> ComMfa:
    """Conta completa que guarda o segredo e os códigos de recuperação, para conferir o MFA de novo."""
    endereco = f"{apelido}@example.org"
    c = m.cliente()
    corpo = {"email": endereco, "nome": apelido.title(), "senha": SENHA, "data_nascimento": "1990-01-01"}
    assert c.post(f"{V1}/auth/cadastro", json=corpo).status_code == 202
    assert c.post(f"{V1}/auth/email/confirmar", json={"token": m.token(endereco)}).status_code == 200
    assert c.post(f"{V1}/auth/login", json={"email": endereco, "senha": SENHA}).status_code == 200
    segredo, codigos = _ativar(m, c)
    return ComMfa(Pessoa(c, uuid.UUID(c.get(f"{V1}/me").json()["id"]), endereco), segredo, codigos)


def _ativar(m: Mundo, c: TestClient) -> tuple[str, list[str]]:
    segredo: str = c.post(f"{V1}/auth/mfa/configurar").json()["segredo"]
    r = c.post(f"{V1}/auth/mfa/ativar", json={"codigo": pyotp.TOTP(segredo).at(m.relogio.agora)})
    assert r.status_code == 200, r.text
    return segredo, r.json()["codigos"]


def _totp(m: Mundo, segredo: str) -> str:
    """Um código do passo seguinte: o mesmo código não vale duas vezes."""
    m.relogio.agora += timedelta(seconds=30)
    return pyotp.TOTP(segredo).at(m.relogio.agora)


def _login(m: Mundo, email: str) -> tuple[TestClient, str]:
    c = m.cliente()
    r = c.post(f"{V1}/auth/login", json={"email": email, "senha": SENHA})
    assert r.status_code == 200, r.text
    etapa: str = r.json()["etapa"]
    return c, etapa


def _reiniciar(pessoa: Pessoa, codigo: str, senha: str = SENHA) -> httpx.Response:
    return pessoa.post("/me/mfa/reiniciar", {"senha": senha, "codigo": codigo})


def _mfa(m: Mundo, usuario_id: uuid.UUID) -> tuple[bool, bool, int]:
    """(tem segredo, está ativo, códigos de recuperação que ainda valem)."""
    [(segredo, ativo)] = m.sql(
        "SELECT mfa_segredo_cifrado IS NOT NULL, mfa_ativado_em IS NOT NULL FROM app.credencial WHERE usuario_id = :u",
        u=usuario_id,
    )
    [(codigos,)] = m.sql(
        "SELECT count(*) FROM app.codigo_recuperacao WHERE usuario_id = :u AND usado_em IS NULL", u=usuario_id
    )
    return segredo, ativo, codigos


def _sessoes_abertas(m: Mundo, usuario_id: uuid.UUID) -> int:
    valor: int = m.sql(
        "SELECT count(*) FROM app.sessao_usuario WHERE usuario_id = :u AND revogada_em IS NULL", u=usuario_id
    )[0][0]
    return valor


def _acoes(m: Mundo, alvo: uuid.UUID, padrao: str) -> list[tuple[str, uuid.UUID | None]]:
    linhas = m.sql(
        "SELECT acao, ator_id FROM app.auditoria WHERE alvo_id = :a AND acao LIKE :p ORDER BY em, id", a=alvo, p=padrao
    )
    return [(acao, ator) for acao, ator in linhas]


def _conferir_aviso(m: Mundo, email: str) -> None:
    aviso = m.ultimo_email(email)
    assert aviso["Subject"] == mfa.ASSUNTO
    texto = aviso.get_content()
    assert "configurar o MFA de novo" in texto and "token=" not in texto


# --- Pela própria pessoa -----------------------------------------------------------------------------------------


def test_reiniciar_o_proprio_mfa(mundo: Mundo) -> None:
    m = mundo
    conta = _com_mfa(m, "titular")
    p = conta.pessoa
    outra, etapa = _login(m, p.email)
    assert etapa == "verificar_mfa"
    assert outra.post(f"{V1}/auth/mfa/verificar", json={"codigo": conta.codigos[0]}).status_code == 200

    # Senha ou código errados: recusado, sem mudar nada.
    assert _codigo(_reiniciar(p, _totp(m, conta.segredo), senha="outra senha qualquer")) == "reautenticacao-invalida"
    assert _codigo(_reiniciar(p, "123456")) == "reautenticacao-invalida"
    assert _codigo(_reiniciar(p, conta.codigos[0])) == "reautenticacao-invalida"  # já usado
    assert _codigo(p.post("/me/mfa/reiniciar", {"senha": SENHA})) == "entrada-invalida"
    assert _mfa(m, p.id) == (True, True, 9)
    assert [a for a, _ in _acoes(m, p.id, "identidade.reautenticacao%")] == ["identidade.reautenticacao_recusada"] * 3

    # Aceito: segredo e códigos apagados, todas as sessões encerradas, aviso por e-mail.
    r = _reiniciar(p, _totp(m, conta.segredo))
    assert r.status_code == 204, r.text
    assert 'senpai_sessao=""' in r.headers["set-cookie"]
    assert _mfa(m, p.id) == (False, False, 0)
    assert _sessoes_abertas(m, p.id) == 0
    assert _codigo(outra.get(f"{V1}/me")) == "nao-autenticado"
    assert _acoes(m, p.id, "identidade.mfa%") == [
        ("identidade.mfa_ativado", p.id),
        ("identidade.mfa_reiniciado", p.id),
    ]
    _conferir_aviso(m, p.email)

    # No próximo login, a pessoa configura o MFA de novo; sem dispensa (D1).
    c, etapa = _login(m, p.email)
    assert etapa == "configurar_mfa"
    assert _codigo(c.get(f"{V1}/me")) == "nao-autenticado"
    segredo, codigos = _ativar(m, c)
    assert segredo != conta.segredo and not set(codigos) & set(conta.codigos)
    assert c.get(f"{V1}/me").status_code == 200

    # Os códigos antigos não valem mais; de novo, agora com um código de recuperação novo.
    nova = Pessoa(c, p.id, p.email)
    assert _codigo(_reiniciar(nova, conta.codigos[1])) == "reautenticacao-invalida"
    assert _reiniciar(nova, codigos[0]).status_code == 204
    assert _mfa(m, p.id) == (False, False, 0)


def test_reiniciar_sem_mfa_ativo(mundo: Mundo) -> None:
    m = mundo
    p = _com_mfa(m, "semmfa").pessoa
    m.sql("UPDATE app.credencial SET mfa_ativado_em = NULL WHERE usuario_id = :u", u=p.id)
    assert _codigo(_reiniciar(p, "123456")) == "mfa-nao-configurado"
    assert p.get("/me").status_code == 200  # a sessão continua


def test_limite_de_tentativas(mundo: Mundo) -> None:
    m = mundo
    conta = _com_mfa(m, "insistente")
    p = conta.pessoa
    for _ in range(5):
        assert _codigo(_reiniciar(p, "123456")) == "reautenticacao-invalida"
    assert _codigo(_reiniciar(p, _totp(m, conta.segredo))) == "muitas-tentativas"
    assert _mfa(m, p.id) == (True, True, 10)


# --- Pelo administrador da plataforma (D2) -----------------------------------------------------------------------


def _reiniciar_de(quem: Pessoa, alvo: uuid.UUID | str) -> httpx.Response:
    return quem.post(f"/admin/usuarios/{alvo}/mfa/reiniciar")


def test_administrador_reinicia_o_mfa(cen: Cenario) -> None:
    m, admin, k = cen.mundo, cen.admin, cen.a.kendoca
    r = _reiniciar_de(admin, k.id)
    assert r.status_code == 204, r.text
    assert "set-cookie" not in r.headers  # a sessão do administrador continua
    assert admin.get("/me").status_code == 200
    assert _mfa(m, k.id) == (False, False, 0)
    assert _sessoes_abertas(m, k.id) == 0
    assert _codigo(k.get("/me")) == "nao-autenticado"
    assert _acoes(m, k.id, "plataforma.%") == [("plataforma.mfa_reiniciado", admin.id)]
    _conferir_aviso(m, k.email)
    assert _login(m, k.email)[1] == "configurar_mfa"
    # Sem MFA ativo, nada a reiniciar.
    assert _codigo(_reiniciar_de(admin, k.id)) == "mfa-nao-configurado"


def test_quem_reinicia_o_mfa_de_outro_e_quem_nao(cen: Cenario) -> None:
    m, admin, a, b = cen.mundo, cen.admin, cen.a, cen.b
    # O gestor não reinicia o MFA nem de quem é do próprio dojo (D2).
    assert _codigo(_reiniciar_de(a.gestor, a.kendoca.id)) == "sem-permissao"
    assert _codigo(_reiniciar_de(cen.fora, a.kendoca.id)) == "sem-permissao"
    # Nem a si mesmo nem outro administrador, pela API; isso só pela linha de comando.
    m.sql("INSERT INTO app.administrador_plataforma (usuario_id) VALUES (:u)", u=b.gestor.id)
    assert _codigo(_reiniciar_de(admin, admin.id)) == "sem-permissao"
    assert _codigo(_reiniciar_de(admin, b.gestor.id)) == "sem-permissao"
    assert _codigo(_reiniciar_de(admin, uuid.uuid4())) == "nao-encontrado"
    assert _codigo(_reiniciar_de(admin, "nao-e-uuid")) == "entrada-invalida"
    assert _codigo(m.cliente().post(f"{V1}/admin/usuarios/{a.kendoca.id}/mfa/reiniciar")) == "nao-autenticado"
    for pessoa in (a.kendoca, admin, b.gestor):
        assert _mfa(m, pessoa.id) == (True, True, 10)
    [(negados,)] = m.sql("SELECT count(*) FROM app.auditoria WHERE acao = 'acesso.negado'")
    assert negados == 4


# --- Linha de comando --------------------------------------------------------------------------------------------


def test_cli_reiniciar_mfa(cen: Cenario, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    m, admin = cen.mundo, cen.admin

    def rodar(*args: str) -> tuple[int, str]:
        codigo = cli.main(["admin", *args])
        saida = capsys.readouterr()
        return codigo, saida.out + saida.err

    capsys.readouterr()
    # Sem a chave e a pasta de e-mails, o aviso não sairia: recusa antes de mexer no banco.
    monkeypatch.delenv(CHAVE_ENV, raising=False)
    monkeypatch.delenv(EMAIL_DIR_ENV, raising=False)
    codigo, saida = rodar("reiniciar-mfa", "--email", admin.email)
    assert codigo == 2 and saida.startswith("erro de configuração:")
    monkeypatch.setenv(CHAVE_ENV, "não é base64")
    monkeypatch.setenv(EMAIL_DIR_ENV, str(m.emails))
    assert rodar("reiniciar-mfa", "--email", admin.email)[0] == 2
    assert _mfa(m, admin.id) == (True, True, 10)

    monkeypatch.setenv(CHAVE_ENV, base64.b64encode(os.urandom(32)).decode())
    monkeypatch.setenv(APP_URL_ENV, "https://app.test")
    # Pela linha de comando, também um administrador.
    assert rodar("reiniciar-mfa", "--email", admin.email.upper()) == (
        0,
        "MFA reiniciado; as sessões terminaram e a pessoa foi avisada por e-mail\n",
    )
    assert _mfa(m, admin.id) == (False, False, 0)
    assert _codigo(admin.get("/me")) == "nao-autenticado"
    capsys.readouterr()  # o log da requisição
    assert _acoes(m, admin.id, "plataforma.%") == [("plataforma.mfa_reiniciado", None)]
    _conferir_aviso(m, admin.email)
    assert "https://app.test/entrar" in m.ultimo_email(admin.email).get_content()

    assert rodar("reiniciar-mfa", "--email", admin.email) == (1, "recusado: a conta não tem MFA ativo\n")
    assert rodar("reiniciar-mfa", "--email", "ninguem@example.org") == (1, "recusado: conta não encontrada\n")


def test_cli_reiniciar_mfa_sem_banco(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    senha = "segredo-que-nao-pode-vazar"
    monkeypatch.setenv("SENPAI_DATABASE_URL", f"postgresql+psycopg://senpai:{senha}@127.0.0.1:1/senpai_db")
    monkeypatch.setenv(CHAVE_ENV, base64.b64encode(os.urandom(32)).decode())
    monkeypatch.setenv(EMAIL_DIR_ENV, str(tmp_path / "emails"))
    assert cli.main(["admin", "reiniciar-mfa", "--email", "x@example.org"]) == 1
    saida = capsys.readouterr()
    assert "erro do banco (OperationalError)" in saida.err
    assert senha not in saida.out + saida.err
