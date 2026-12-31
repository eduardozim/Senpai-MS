"""API de identidade contra o PostgreSQL (F06-03, #108): fluxos completos, casos negados e limites.

Cada teste usa um banco novo, clonado do modelo migrado. O relógio é controlado pelo teste. A API conecta com o
papel de teste da aplicação, sujeito ao RLS (F06-04, #110).
"""

from __future__ import annotations

import email
import email.policy
import json
import os
import re
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
import pyotp
import pytest
from conftest import como_app
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from starlette.types import Message, Receive, Scope, Send

from senpai_backend.api.app import create_app
from senpai_backend.api.config import Configuracao
from senpai_backend.api.dependencias import COOKIE
from senpai_backend.identidade import tokens
from senpai_backend.identidade.chaves import Chaves
from senpai_backend.identidade.config import ConfigIdentidade
from senpai_backend.identidade.servico import Identidade

pytestmark = pytest.mark.postgres

ORIGEM = "https://app.test"
EMAIL = "pessoa@example.org"
SENHA = "uma senha longa o bastante"
NASCIMENTO = "1990-05-20"


@dataclass
class Relogio:
    agora: datetime = field(default_factory=lambda: datetime.now(UTC).replace(microsecond=0))

    def __call__(self) -> datetime:
        return self.agora

    def avancar(self, **delta: float) -> None:
        self.agora += timedelta(**delta)


@dataclass
class Ambiente:
    client: TestClient
    relogio: Relogio
    emails: Path
    engine: Engine

    def ultimo_email(self) -> email.message.EmailMessage:
        arquivos = sorted(self.emails.glob("*.eml"))
        assert arquivos, "nenhum e-mail gravado"
        mensagem = email.message_from_bytes(arquivos[-1].read_bytes(), policy=email.policy.default)
        assert isinstance(mensagem, email.message.EmailMessage)
        return mensagem

    def token_do_ultimo_email(self) -> str:
        corpo = self.ultimo_email().get_content()
        achado = re.search(r"token=([A-Za-z0-9_-]+)", corpo)
        assert achado is not None
        return achado.group(1)

    def quantos_emails(self) -> int:
        return len(list(self.emails.glob("*.eml")))

    def sql(self, comando: str, **params: object) -> list[tuple[object, ...]]:
        with self.engine.begin() as conn:
            resultado = conn.execute(text(comando), params)
            return [tuple(linha) for linha in resultado] if resultado.returns_rows else []

    def cadastrar(self, email_: str = EMAIL, senha: str = SENHA, nascimento: str = NASCIMENTO) -> None:
        r = self.client.post(
            "/api/v1/auth/cadastro",
            json={"email": email_, "nome": " Pessoa ", "senha": senha, "data_nascimento": nascimento},
        )
        assert r.status_code == 202, r.text

    def confirmar(self) -> None:
        r = self.client.post("/api/v1/auth/email/confirmar", json={"token": self.token_do_ultimo_email()})
        assert r.status_code == 200, r.text

    def login(self, email_: str = EMAIL, senha: str = SENHA) -> str:
        r = self.client.post("/api/v1/auth/login", json={"email": email_, "senha": senha})
        assert r.status_code == 200, r.text
        etapa: str = r.json()["etapa"]
        return etapa

    def codigo(self, segredo: str, passos: int = 0) -> str:
        return pyotp.TOTP(segredo).at(self.relogio.agora + timedelta(seconds=30 * passos))

    def conta_completa(self) -> tuple[str, list[str]]:
        """Cadastro, confirmação, login e MFA ativado. Devolve o segredo TOTP e os códigos de recuperação."""
        self.cadastrar()
        self.confirmar()
        assert self.login() == "configurar_mfa"
        segredo = self.client.post("/api/v1/auth/mfa/configurar").json()["segredo"]
        r = self.client.post("/api/v1/auth/mfa/ativar", json={"codigo": self.codigo(segredo)})
        assert r.status_code == 200, r.text
        return segredo, r.json()["codigos"]

    def segundo_login(self, segredo: str) -> None:
        """Login com MFA ativo, num passo TOTP novo."""
        self.relogio.avancar(seconds=30)
        assert self.login() == "verificar_mfa"
        r = self.client.post("/api/v1/auth/mfa/verificar", json={"codigo": self.codigo(segredo)})
        assert r.status_code == 200, r.text


def _config(tmp_path: Path, engine: Engine, papel: tuple[str, str]) -> Configuracao:
    return Configuracao(
        database_url=como_app(engine.url, papel),
        identidade=ConfigIdentidade(chaves=Chaves(os.urandom(32)), email_dir=tmp_path / "emails"),
        origens=(ORIGEM,),
    )


def _client(config: Configuracao, relogio: Relogio | None = None) -> TestClient:
    # https: o cookie é Secure, e o cliente só o devolve por HTTPS.
    return TestClient(create_app(config, relogio), base_url="https://testserver", headers={"Origin": ORIGEM})


@pytest.fixture
def amb(legado_engine: Engine, tmp_path: Path, papel_app: tuple[str, str]) -> Iterator[Ambiente]:
    relogio = Relogio()
    with _client(_config(tmp_path, legado_engine, papel_app), relogio) as client:
        yield Ambiente(client, relogio, tmp_path / "emails", legado_engine)


def _codigo(resposta: httpx.Response) -> str:
    assert resposta.headers["content-type"] == "application/problem+json"
    codigo: str = resposta.json()["codigo"]
    return codigo


# --- Fluxo completo ---------------------------------------------------------------------------------------------


def test_fluxo_completo(amb: Ambiente, capsys: pytest.CaptureFixture[str]) -> None:
    amb.cadastrar()
    confirmacao = amb.ultimo_email()
    assert confirmacao["To"] == EMAIL and "confirme" in confirmacao["Subject"]
    token_confirmacao = amb.token_do_ultimo_email()
    amb.confirmar()

    r = amb.client.post("/api/v1/auth/login", json={"email": "  PESSOA@example.org", "senha": SENHA})
    assert r.json() == {"etapa": "configurar_mfa", "validade_mfa_h": 24}
    cookie = r.headers["set-cookie"]
    for atributo in ("HttpOnly", "Secure", "SameSite=strict", "Path=/api", "Max-Age=300"):
        assert atributo in cookie
    assert r.headers["cache-control"] == "no-store"

    # Pré-sessão não abre o perfil.
    assert _codigo(amb.client.get("/api/v1/me")) == "nao-autenticado"

    config = amb.client.post("/api/v1/auth/mfa/configurar").json()
    assert config["uri"].startswith("otpauth://totp/SenpAI:")
    pre_token = amb.client.cookies.get(COOKIE)
    r = amb.client.post("/api/v1/auth/mfa/ativar", json={"codigo": amb.codigo(config["segredo"])})
    codigos = r.json()["codigos"]
    assert len(codigos) == 10
    assert "Max-Age=43200" in r.headers["set-cookie"]
    assert amb.client.cookies.get(COOKIE) != pre_token  # o token muda com o privilégio

    perfil = amb.client.get("/api/v1/me").json()
    assert perfil["email"] == EMAIL and perfil["nome"] == "Pessoa" and perfil["mfa_ativo"] is True
    assert perfil["data_nascimento"] == NASCIMENTO

    [sessao] = amb.client.get("/api/v1/auth/sessoes").json()
    assert sessao["atual"] is True

    assert amb.client.post("/api/v1/auth/logout").status_code == 204
    assert _codigo(amb.client.get("/api/v1/me")) == "nao-autenticado"

    # Nada de segredo em log, nem a senha, nem tokens, nem códigos.
    saida = capsys.readouterr()
    for segredo in (SENHA, token_confirmacao, config["segredo"], pre_token or "-", *codigos):
        assert segredo not in saida.out and segredo not in saida.err

    # Banco: só hashes e o segredo cifrado; auditoria sem e-mail.
    [(senha_hash, cifrado)] = amb.sql("SELECT senha_hash, mfa_segredo_cifrado FROM app.credencial")
    assert isinstance(senha_hash, str) and senha_hash.startswith("$argon2id$")
    assert isinstance(cifrado, bytes) and config["segredo"].encode() not in cifrado
    acoes = [a for (a,) in amb.sql("SELECT acao FROM app.auditoria WHERE acao LIKE 'identidade.%' ORDER BY em")]
    assert acoes == [
        "identidade.cadastro",
        "identidade.email_confirmado",
        "identidade.mfa_ativado",
        "identidade.login_aceito",
        "identidade.logout",
    ]


def test_segundo_login_e_codigo_de_recuperacao(amb: Ambiente) -> None:
    segredo, codigos = amb.conta_completa()
    amb.segundo_login(segredo)

    # O mesmo código não vale de novo.
    assert amb.login() == "verificar_mfa"
    repetido = amb.client.post("/api/v1/auth/mfa/verificar", json={"codigo": amb.codigo(segredo)})
    assert _codigo(repetido) == "codigo-mfa-invalido"

    # Código de recuperação, como o usuário digitar, vale uma única vez.
    digitado = codigos[0].lower().replace("-", " ")
    assert amb.client.post("/api/v1/auth/mfa/verificar", json={"codigo": digitado}).status_code == 200
    amb.login()
    usado = amb.client.post("/api/v1/auth/mfa/verificar", json={"codigo": codigos[0]})
    assert _codigo(usado) == "codigo-mfa-invalido"
    acoes = [a for (a,) in amb.sql("SELECT acao FROM app.auditoria WHERE acao = 'identidade.codigo_recuperacao_usado'")]
    assert len(acoes) == 1


def test_mfa_estados_invalidos(amb: Ambiente) -> None:
    amb.cadastrar()
    amb.confirmar()
    amb.login()
    assert _codigo(amb.client.post("/api/v1/auth/mfa/ativar", json={"codigo": "123456"})) == "mfa-nao-configurado"
    assert _codigo(amb.client.post("/api/v1/auth/mfa/verificar", json={"codigo": "123456"})) == "mfa-nao-configurado"
    segredo = amb.client.post("/api/v1/auth/mfa/configurar").json()["segredo"]
    amb.client.post("/api/v1/auth/mfa/ativar", json={"codigo": amb.codigo(segredo)})
    amb.relogio.avancar(seconds=30)
    amb.login()
    assert _codigo(amb.client.post("/api/v1/auth/mfa/configurar")) == "mfa-ja-ativo"
    assert _codigo(amb.client.post("/api/v1/auth/mfa/ativar", json={"codigo": "123456"})) == "mfa-ja-ativo"


def test_mfa_cinco_erros_revogam_a_pre_sessao(amb: Ambiente) -> None:
    segredo, _ = amb.conta_completa()
    amb.relogio.avancar(seconds=30)
    amb.login()
    for _ in range(4):
        r = amb.client.post("/api/v1/auth/mfa/verificar", json={"codigo": "000000"})
        assert _codigo(r) == "codigo-mfa-invalido"
    assert _codigo(amb.client.post("/api/v1/auth/mfa/verificar", json={"codigo": "000000"})) == "muitas-tentativas"
    # A pré-sessão foi revogada: nem o código certo vale mais nela.
    r = amb.client.post("/api/v1/auth/mfa/verificar", json={"codigo": amb.codigo(segredo)})
    assert _codigo(r) == "nao-autenticado"
    # As falhas de MFA contam no limite da conta (5 em 15 min): o login fica bloqueado.
    r = amb.client.post("/api/v1/auth/login", json={"email": EMAIL, "senha": SENHA})
    assert _codigo(r) == "muitas-tentativas"
    assert int(r.headers["retry-after"]) > 0


def test_ativacao_com_codigo_errado(amb: Ambiente) -> None:
    amb.cadastrar()
    amb.confirmar()
    amb.login()
    amb.client.post("/api/v1/auth/mfa/configurar")
    assert _codigo(amb.client.post("/api/v1/auth/mfa/ativar", json={"codigo": "abc"})) == "codigo-mfa-invalido"


# --- Cadastro, confirmação e enumeração -------------------------------------------------------------------------


def test_cadastro_nao_revela_conta_existente(amb: Ambiente) -> None:
    amb.cadastrar()
    primeiro = amb.ultimo_email()
    # Ainda sem confirmar: um cadastro repetido reenvia a confirmação.
    amb.cadastrar()
    assert "confirme" in amb.ultimo_email()["Subject"] and amb.ultimo_email() is not primeiro
    amb.confirmar()
    r = amb.client.post(
        "/api/v1/auth/cadastro",
        json={"email": EMAIL, "nome": "Outra", "senha": "outra senha qualquer", "data_nascimento": NASCIMENTO},
    )
    assert (r.status_code, r.json()) == (202, {"status": "verifique-o-email"})
    assert "tentativa de cadastro" in amb.ultimo_email()["Subject"]
    assert amb.sql("SELECT count(*) FROM app.usuario") == [(1,)]


@pytest.mark.parametrize(
    ("dados", "status", "codigo"),
    [
        ({"email": "sem-arroba"}, 422, "email-invalido"),
        ({"senha": "curta"}, 422, "senha-fraca"),
        ({"data_nascimento": "2999-01-01"}, 422, "data-nascimento-invalida"),
        ({"data_nascimento": "1800-01-01"}, 422, "data-nascimento-invalida"),
        ({"nome": "   "}, 422, "entrada-invalida"),
        ({"data_nascimento": "2015-01-01"}, 403, "menor-requer-responsavel"),
    ],
)
def test_cadastro_recusado_nao_grava_nada(amb: Ambiente, dados: dict[str, str], status: int, codigo: str) -> None:
    corpo = {"email": EMAIL, "nome": "Pessoa", "senha": SENHA, "data_nascimento": NASCIMENTO, **dados}
    r = amb.client.post("/api/v1/auth/cadastro", json=corpo)
    assert (r.status_code, _codigo(r)) == (status, codigo)
    assert amb.sql("SELECT count(*) FROM app.usuario") == [(0,)]
    assert amb.quantos_emails() == 0


def test_confirmacao_invalida(amb: Ambiente) -> None:
    amb.cadastrar()
    token = amb.token_do_ultimo_email()
    assert _codigo(amb.client.post("/api/v1/auth/email/confirmar", json={"token": "x" * 43})) == "token-invalido"
    amb.relogio.avancar(hours=25)
    assert _codigo(amb.client.post("/api/v1/auth/email/confirmar", json={"token": token})) == "token-invalido"


def test_confirmar_nao_reativa_conta_suspensa(amb: Ambiente) -> None:
    amb.cadastrar()
    amb.sql("UPDATE app.usuario SET situacao = 'suspensa'")
    amb.confirmar()
    assert amb.sql("SELECT situacao, email_confirmado_em IS NOT NULL FROM app.usuario") == [("suspensa", True)]


def test_relogio_padrao() -> None:
    agora = create_app(Configuracao(database_url=None)).state.relogio()
    assert agora.tzinfo is not None and abs(agora - datetime.now(UTC)) < timedelta(seconds=5)


def test_confirmacao_repetida(amb: Ambiente) -> None:
    amb.cadastrar()
    amb.cadastrar()  # dois links válidos
    primeiro, segundo = sorted(amb.emails.glob("*.eml"))
    tokens = []
    for arquivo in (primeiro, segundo):
        corpo = email.message_from_bytes(arquivo.read_bytes(), policy=email.policy.default)
        assert isinstance(corpo, email.message.EmailMessage)
        achado = re.search(r"token=([A-Za-z0-9_-]+)", corpo.get_content())
        assert achado is not None
        tokens.append(achado.group(1))
    for token in tokens:
        assert amb.client.post("/api/v1/auth/email/confirmar", json={"token": token}).status_code == 200
    assert _codigo(amb.client.post("/api/v1/auth/email/confirmar", json={"token": tokens[0]})) == "token-invalido"
    confirmacoes = amb.sql("SELECT count(*) FROM app.auditoria WHERE acao = 'identidade.email_confirmado'")
    assert confirmacoes == [(1,)]


# --- Login e limites --------------------------------------------------------------------------------------------


def test_login_recusado_igual_com_e_sem_conta(amb: Ambiente) -> None:
    amb.cadastrar()
    amb.confirmar()
    errada = amb.client.post("/api/v1/auth/login", json={"email": EMAIL, "senha": "senha errada demais"})
    sem_conta = amb.client.post("/api/v1/auth/login", json={"email": "outra@example.org", "senha": SENHA})
    invalido = amb.client.post("/api/v1/auth/login", json={"email": "invalido", "senha": SENHA})
    for r in (errada, sem_conta, invalido):
        assert r.status_code == 401
        corpo = r.json()
        corpo.pop("request_id")
        assert corpo == {
            "type": "urn:senpai:erro:credenciais-invalidas",
            "title": "E-mail ou senha incorretos",
            "status": 401,
            "codigo": "credenciais-invalidas",
        }
        assert "set-cookie" not in r.headers


def test_login_sem_confirmar_e_suspenso(amb: Ambiente) -> None:
    amb.cadastrar()
    r = amb.client.post("/api/v1/auth/login", json={"email": EMAIL, "senha": SENHA})
    assert _codigo(r) == "email-nao-confirmado"
    amb.confirmar()
    amb.sql("UPDATE app.usuario SET situacao = 'suspensa'")
    assert _codigo(amb.client.post("/api/v1/auth/login", json={"email": EMAIL, "senha": SENHA})) == "conta-suspensa"


def test_conta_suspensa_perde_a_sessao(amb: Ambiente) -> None:
    amb.conta_completa()
    amb.sql("UPDATE app.usuario SET situacao = 'suspensa'")
    assert _codigo(amb.client.get("/api/v1/me")) == "conta-suspensa"


def test_limite_por_conta_e_janela(amb: Ambiente) -> None:
    amb.cadastrar()
    amb.confirmar()
    for _ in range(5):
        r = amb.client.post("/api/v1/auth/login", json={"email": EMAIL, "senha": "senha errada demais"})
        assert _codigo(r) == "credenciais-invalidas"
    bloqueado = amb.client.post("/api/v1/auth/login", json={"email": EMAIL, "senha": SENHA})
    assert _codigo(bloqueado) == "muitas-tentativas"
    assert 0 < int(bloqueado.headers["retry-after"]) <= 15 * 60 + 1
    amb.relogio.avancar(minutes=16)
    assert amb.login() == "configurar_mfa"
    # O IP nunca é guardado em claro.
    chaves = [c for (c,) in amb.sql("SELECT chave FROM app.limite_tentativa")]
    assert chaves and all(re.fullmatch(r"(conta:[0-9a-f-]{36}|ip-\w+:[0-9a-f]{64})", str(c)) for c in chaves)
    assert not any("testclient" in str(c) for c in chaves)


def test_limite_por_ip(amb: Ambiente) -> None:
    for i in range(20):
        r = amb.client.post("/api/v1/auth/login", json={"email": f"n{i}@example.org", "senha": SENHA})
        assert _codigo(r) == "credenciais-invalidas"
    assert _codigo(amb.client.post("/api/v1/auth/login", json={"email": EMAIL, "senha": SENHA})) == "muitas-tentativas"


def test_limite_de_emails_por_ip(amb: Ambiente) -> None:
    for i in range(10):
        r = amb.client.post("/api/v1/auth/recuperacao", json={"email": f"n{i}@example.org"})
        assert r.status_code == 202
    assert _codigo(amb.client.post("/api/v1/auth/recuperacao", json={"email": EMAIL})) == "muitas-tentativas"


def test_login_grava_a_sessao_antes_de_responder(
    legado_engine: Engine, tmp_path: Path, papel_app: tuple[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """#239: a transação é gravada antes do início da resposta, senão a próxima chamada pode não achar a sessão."""
    eventos: list[str] = []
    commit_original = Session.commit

    def commit(self: Session) -> None:
        eventos.append("commit")
        commit_original(self)

    monkeypatch.setattr(Session, "commit", commit)
    relogio = Relogio()
    app = create_app(_config(tmp_path, legado_engine, papel_app), relogio)

    async def registrar(scope: Scope, receive: Receive, send: Send) -> None:
        async def enviar(mensagem: Message) -> None:
            if mensagem["type"] == "http.response.start":
                eventos.append("resposta")
            await send(mensagem)

        await app(scope, receive, enviar)

    with TestClient(registrar, base_url="https://testserver", headers={"Origin": ORIGEM}) as client:
        amb = Ambiente(client, relogio, tmp_path / "emails", legado_engine)
        amb.cadastrar()
        amb.confirmar()
        eventos.clear()
        assert amb.login() == "configurar_mfa"
        assert "commit" in eventos and eventos[-1] == "resposta", eventos
        eventos.clear()
        # A pré-sessão recém-criada já vale na chamada seguinte.
        assert client.post("/api/v1/auth/mfa/configurar").status_code == 200
        assert "commit" in eventos and eventos[-1] == "resposta", eventos


# --- Sessões ----------------------------------------------------------------------------------------------------


def test_pre_sessao_e_sessao_expiram(amb: Ambiente) -> None:
    segredo, _ = amb.conta_completa()
    amb.relogio.avancar(minutes=59)
    assert amb.client.get("/api/v1/me").status_code == 200  # o uso renova a inatividade
    amb.relogio.avancar(minutes=61)
    assert _codigo(amb.client.get("/api/v1/me")) == "sessao-expirada"

    amb.relogio.avancar(seconds=30)
    amb.login()
    amb.relogio.avancar(minutes=6)
    r = amb.client.post("/api/v1/auth/mfa/verificar", json={"codigo": amb.codigo(segredo)})
    assert _codigo(r) == "sessao-expirada"


def test_duracao_maxima(amb: Ambiente) -> None:
    amb.conta_completa()
    for _ in range(13):  # 13 x 59 min > 12 h
        amb.relogio.avancar(minutes=59)
        amb.client.get("/api/v1/me")
    assert _codigo(amb.client.get("/api/v1/me")) == "sessao-expirada"


def test_listar_e_revogar_sessoes(amb: Ambiente) -> None:
    segredo, _ = amb.conta_completa()
    # Outro dispositivo: outro cliente, mesma conta.
    with _client(amb.client.app.state.config, amb.relogio) as outro:  # type: ignore[attr-defined]
        amb.relogio.avancar(seconds=30)
        outro.post("/api/v1/auth/login", json={"email": EMAIL, "senha": SENHA})
        r = outro.post("/api/v1/auth/mfa/verificar", json={"codigo": amb.codigo(segredo)})
        assert r.status_code == 200
        sessoes = amb.client.get("/api/v1/auth/sessoes").json()
        assert len(sessoes) == 2
        [alheia] = [s for s in sessoes if not s["atual"]]
        assert amb.client.delete(f"/api/v1/auth/sessoes/{alheia['id']}").status_code == 204
        assert _codigo(outro.get("/api/v1/me")) == "nao-autenticado"
        r = amb.client.delete(f"/api/v1/auth/sessoes/{alheia['id']}")
        assert _codigo(r) == "sessao-nao-encontrada"
    desconhecida = "00000000-0000-4000-8000-000000000099"
    assert _codigo(amb.client.delete(f"/api/v1/auth/sessoes/{desconhecida}")) == "sessao-nao-encontrada"


def test_sessao_de_outra_conta_nao_e_revogavel(amb: Ambiente) -> None:
    amb.conta_completa()
    [minha] = amb.client.get("/api/v1/auth/sessoes").json()
    amb.client.cookies.clear()
    amb.cadastrar("outra@example.org")
    amb.confirmar()
    amb.login("outra@example.org")
    segredo = amb.client.post("/api/v1/auth/mfa/configurar").json()["segredo"]
    amb.client.post("/api/v1/auth/mfa/ativar", json={"codigo": amb.codigo(segredo)})
    assert _codigo(amb.client.delete(f"/api/v1/auth/sessoes/{minha['id']}")) == "sessao-nao-encontrada"


def test_logout_da_pre_sessao(amb: Ambiente) -> None:
    amb.cadastrar()
    amb.confirmar()
    amb.login()
    r = amb.client.post("/api/v1/auth/logout")
    assert r.status_code == 204
    assert 'senpai_sessao=""' in r.headers["set-cookie"] or "Max-Age=0" in r.headers["set-cookie"]
    assert _codigo(amb.client.post("/api/v1/auth/mfa/configurar")) == "nao-autenticado"


# --- Recuperação de senha ---------------------------------------------------------------------------------------


def test_recuperacao_completa(amb: Ambiente) -> None:
    segredo, _ = amb.conta_completa()
    sessao_antiga = amb.client.cookies.get(COOKIE)
    assert amb.client.post("/api/v1/auth/recuperacao", json={"email": EMAIL}).status_code == 202
    assert "redefinição" in amb.ultimo_email()["Subject"]
    token = amb.token_do_ultimo_email()

    r = amb.client.post("/api/v1/auth/recuperacao/concluir", json={"token": token, "nova_senha": "curta"})
    assert _codigo(r) == "senha-fraca"
    nova = "outra senha bem comprida"
    r = amb.client.post("/api/v1/auth/recuperacao/concluir", json={"token": token, "nova_senha": nova})
    assert r.json() == {"status": "senha-redefinida"}
    # Todas as sessões foram encerradas.
    assert amb.client.cookies.get(COOKIE) == sessao_antiga
    assert _codigo(amb.client.get("/api/v1/me")) == "nao-autenticado"
    # O token não vale de novo; a senha antiga não entra; a nova entra, e o MFA continua valendo.
    r = amb.client.post("/api/v1/auth/recuperacao/concluir", json={"token": token, "nova_senha": nova})
    assert _codigo(r) == "token-invalido"
    r = amb.client.post("/api/v1/auth/login", json={"email": EMAIL, "senha": SENHA})
    assert _codigo(r) == "credenciais-invalidas"
    amb.relogio.avancar(seconds=30)
    assert amb.login(senha=nova) == "verificar_mfa"
    assert amb.client.post("/api/v1/auth/mfa/verificar", json={"codigo": amb.codigo(segredo)}).status_code == 200


def test_recuperacao_sem_conta_ou_expirada(amb: Ambiente) -> None:
    for email_ in ("ninguem@example.org", "invalido"):
        r = amb.client.post("/api/v1/auth/recuperacao", json={"email": email_})
        assert (r.status_code, r.json()) == (202, {"status": "verifique-o-email"})
    assert amb.quantos_emails() == 0
    amb.cadastrar()  # sem confirmar: não recebe link de recuperação
    antes = amb.quantos_emails()
    amb.client.post("/api/v1/auth/recuperacao", json={"email": EMAIL})
    assert amb.quantos_emails() == antes
    amb.confirmar()
    amb.client.post("/api/v1/auth/recuperacao", json={"email": EMAIL})
    token = amb.token_do_ultimo_email()
    amb.relogio.avancar(minutes=31)
    r = amb.client.post("/api/v1/auth/recuperacao/concluir", json={"token": token, "nova_senha": "x" * 20})
    assert _codigo(r) == "token-invalido"


# --- Perfil -----------------------------------------------------------------------------------------------------


def test_alterar_perfil(amb: Ambiente) -> None:
    amb.conta_completa()
    r = amb.client.patch("/api/v1/me", json={"nome": "  Nome Novo "})
    assert (r.json()["nome"], r.json()["graduacao"]) == ("Nome Novo", None)
    # A graduação vem do gestor ou do administrador (#173; ADR 0014): o perfil recusa o campo, mesmo nulo.
    for graduacao in ("dan2", None):
        r = amb.client.patch("/api/v1/me", json={"nome": "Outro", "graduacao": graduacao})
        assert _codigo(r) == "entrada-invalida"
    assert amb.client.get("/api/v1/me").json()["nome"] == "Nome Novo"
    r = amb.client.patch("/api/v1/me", json={})
    assert r.json()["nome"] == "Nome Novo"
    r = amb.client.patch("/api/v1/me", json={"nome": None})
    assert r.json()["nome"] == "Nome Novo"
    assert _codigo(amb.client.patch("/api/v1/me", json={"nome": "  "})) == "entrada-invalida"
    alteracoes = amb.sql("SELECT count(*) FROM app.auditoria WHERE acao = 'identidade.perfil_alterado'")
    assert alteracoes == [(3,)]


# --- Origem e configuração --------------------------------------------------------------------------------------


def test_origem(amb: Ambiente) -> None:
    corpo = {"email": EMAIL, "nome": "Pessoa", "senha": SENHA, "data_nascimento": NASCIMENTO}
    r = amb.client.post("/api/v1/auth/cadastro", json=corpo, headers={"Origin": "https://malicioso.test"})
    assert _codigo(r) == "origem-recusada"
    # Sem Origin e sem cookie (outro cliente que não o navegador): aceito.
    del amb.client.headers["Origin"]
    assert amb.client.post("/api/v1/auth/cadastro", json=corpo).status_code == 202
    amb.confirmar()
    amb.client.headers["Origin"] = ORIGEM
    amb.login()
    # Com cookie, o Origin passa a ser obrigatório.
    del amb.client.headers["Origin"]
    assert _codigo(amb.client.post("/api/v1/auth/mfa/configurar")) == "origem-recusada"
    # GET não precisa de Origin.
    assert _codigo(amb.client.get("/api/v1/me")) == "nao-autenticado"


# --- Cliente móvel (ADR 0011) -------------------------------------------------------------------------------------

# --- MFA-1 (ADR 0010): MFA opcional em ambiente local -----------------------------------------------------------


def test_mfa_desligado_conta_sem_mfa_entra_direto(
    legado_engine: Engine, tmp_path: Path, papel_app: tuple[str, str]
) -> None:
    relogio = Relogio()
    config = _config(tmp_path, legado_engine, papel_app)
    assert config.identidade is not None
    sem_mfa = replace(config, identidade=replace(config.identidade, mfa_obrigatorio=False))
    with _client(config, relogio) as client:
        obrigatorio = Ambiente(client, relogio, tmp_path / "emails", legado_engine)
        segredo, _ = obrigatorio.conta_completa()
        obrigatorio.cadastrar("outra@example.org")
        obrigatorio.confirmar()
    with _client(sem_mfa, relogio) as client:
        amb = Ambiente(client, relogio, tmp_path / "emails", legado_engine)
        # Sem MFA ativado: a sessão já sai completa, sem pré-sessão.
        assert amb.login("outra@example.org") == "concluido"
        perfil = amb.client.get("/api/v1/me")
        assert perfil.status_code == 200, perfil.text
        assert perfil.json()["mfa_ativo"] is False
        assert _codigo(amb.client.post("/api/v1/auth/mfa/configurar")) == "nao-autenticado"
        estados = amb.sql(
            "SELECT estado FROM app.sessao_usuario s JOIN app.usuario u ON u.id = s.usuario_id "
            "WHERE u.email = 'outra@example.org'"
        )
        assert estados == [("ativa",)]
        amb.client.cookies.clear()
        # Com MFA ativo, o código continua sendo pedido.
        amb.segundo_login(segredo)
    acoes = [a for (a,) in amb.sql("SELECT acao FROM app.auditoria WHERE acao LIKE 'identidade.login%' ORDER BY id")]
    assert acoes.count("identidade.login_sem_mfa") == 1
    assert acoes.count("identidade.login_aceito") == 2  # ativação do MFA e segundo login


MOVEL = {"X-Senpai-Cliente": "senpai-mobile"}


def _bearer(token: str) -> dict[str, str]:
    return {**MOVEL, "Authorization": f"Bearer {token}"}


@pytest.fixture
def movel(legado_engine: Engine, tmp_path: Path, papel_app: tuple[str, str]) -> Iterator[Ambiente]:
    relogio = Relogio()
    config = replace(_config(tmp_path, legado_engine, papel_app), cliente_mobile=True)
    with _client(config, relogio) as client:
        yield Ambiente(client, relogio, tmp_path / "emails", legado_engine)


def _como_app(amb: Ambiente) -> None:
    """Daqui em diante o cliente é o app: sem cookie e sem Origin."""
    amb.client.cookies.clear()
    del amb.client.headers["Origin"]


def _login_movel(amb: Ambiente, segredo: str) -> str:
    """Login pelo app numa conta com MFA ativo. Devolve o token da sessão completa."""
    amb.relogio.avancar(seconds=30)
    r = amb.client.post("/api/v1/auth/login", json={"email": EMAIL, "senha": SENHA}, headers=MOVEL)
    assert r.status_code == 200, r.text
    pre: str = r.json()["token"]
    r = amb.client.post("/api/v1/auth/mfa/verificar", json={"codigo": amb.codigo(segredo)}, headers=_bearer(pre))
    assert r.status_code == 200, r.text
    token: str = r.json()["token"]
    return token


def test_cliente_movel_fluxo_completo(movel: Ambiente, capsys: pytest.CaptureFixture[str]) -> None:
    segredo, _ = movel.conta_completa()
    _como_app(movel)
    movel.relogio.avancar(seconds=30)

    r = movel.client.post("/api/v1/auth/login", json={"email": EMAIL, "senha": SENHA}, headers=MOVEL)
    assert r.status_code == 200, r.text
    assert "set-cookie" not in r.headers
    assert r.headers["cache-control"] == "no-store"
    assert r.json()["etapa"] == "verificar_mfa"
    pre = r.json()["token"]

    # A pré-sessão não abre o perfil, como com o cookie.
    assert _codigo(movel.client.get("/api/v1/me", headers=_bearer(pre))) == "nao-autenticado"

    r = movel.client.post("/api/v1/auth/mfa/verificar", json={"codigo": movel.codigo(segredo)}, headers=_bearer(pre))
    assert r.status_code == 200, r.text
    assert "set-cookie" not in r.headers
    assert r.json()["status"] == "autenticado"
    token = r.json()["token"]
    assert token != pre  # o token muda com o privilégio
    assert _codigo(movel.client.get("/api/v1/me", headers=_bearer(pre))) == "nao-autenticado"

    assert movel.client.get("/api/v1/me", headers=_bearer(token)).json()["email"] == EMAIL
    sessoes = movel.client.get("/api/v1/auth/sessoes", headers=_bearer(token)).json()
    assert len(sessoes) == 2 and [s["atual"] for s in sessoes].count(True) == 1  # navegador e app

    # Mutação com Bearer e sem Origin: aceita; o logout encerra o token.
    assert movel.client.post("/api/v1/auth/logout", headers=_bearer(token)).status_code == 204
    assert _codigo(movel.client.get("/api/v1/me", headers=_bearer(token))) == "nao-autenticado"

    saida = capsys.readouterr()
    for segredo_ in (pre, token):
        assert segredo_ not in saida.out and segredo_ not in saida.err
    [(hashes,)] = movel.sql("SELECT count(*) FROM app.sessao_usuario WHERE token_sha256 IN (:a, :b)", a=pre, b=token)
    assert hashes == 0  # o banco guarda só o resumo


def test_cliente_movel_ativa_o_mfa(movel: Ambiente) -> None:
    movel.cadastrar()
    movel.confirmar()
    _como_app(movel)
    r = movel.client.post("/api/v1/auth/login", json={"email": EMAIL, "senha": SENHA}, headers=MOVEL)
    assert r.json()["etapa"] == "configurar_mfa"
    pre = r.json()["token"]
    segredo = movel.client.post("/api/v1/auth/mfa/configurar", headers=_bearer(pre)).json()["segredo"]
    r = movel.client.post("/api/v1/auth/mfa/ativar", json={"codigo": movel.codigo(segredo)}, headers=_bearer(pre))
    assert r.status_code == 200, r.text
    assert "set-cookie" not in r.headers
    assert len(r.json()["codigos"]) == 10
    assert movel.client.get("/api/v1/me", headers=_bearer(r.json()["token"])).json()["mfa_ativo"] is True


def test_cliente_movel_sem_cabecalho(movel: Ambiente) -> None:
    # Modo ligado, mas sem o cabeçalho do cliente: igual ao navegador (cookie, sem token no corpo).
    movel.conta_completa()
    movel.relogio.avancar(seconds=30)
    r = movel.client.post("/api/v1/auth/login", json={"email": EMAIL, "senha": SENHA})
    assert r.json() == {"etapa": "verificar_mfa", "validade_mfa_h": 24}
    assert COOKIE in r.headers["set-cookie"]
    pre = movel.client.cookies.get(COOKIE)
    assert pre
    movel.client.cookies.clear()
    r = movel.client.post(
        "/api/v1/auth/mfa/verificar", json={"codigo": "000000"}, headers={"Authorization": f"Bearer {pre}"}
    )
    assert _codigo(r) == "nao-autenticado"


def test_cliente_movel_modo_desligado(amb: Ambiente) -> None:
    # Modo desligado: o cabeçalho do cliente não muda nada e o Bearer não vale.
    amb.conta_completa()
    amb.relogio.avancar(seconds=30)
    r = amb.client.post("/api/v1/auth/login", json={"email": EMAIL, "senha": SENHA}, headers=MOVEL)
    assert r.json() == {"etapa": "verificar_mfa", "validade_mfa_h": 24}
    pre = amb.client.cookies.get(COOKIE)
    assert pre
    amb.client.cookies.clear()
    assert _codigo(amb.client.post("/api/v1/auth/mfa/verificar", json={"codigo": "000000"}, headers=_bearer(pre))) == (
        "nao-autenticado"
    )


def test_cliente_movel_tokens_recusados(movel: Ambiente) -> None:
    segredo, _ = movel.conta_completa()
    navegador = movel.client.cookies.get(COOKIE)
    assert navegador
    _como_app(movel)
    token = _login_movel(movel, segredo)

    for cabecalhos in (
        _bearer("nao-existe"),
        {**MOVEL, "Authorization": "Basic eHl6"},
        {**MOVEL, "Authorization": "Bearer "},
    ):
        assert _codigo(movel.client.get("/api/v1/me", headers=cabecalhos)) == "nao-autenticado"

    # Cookie e Bearer juntos: recusado, mesmo com os dois válidos.
    r = movel.client.get("/api/v1/me", headers={**_bearer(token), "Cookie": f"{COOKIE}={navegador}"})
    assert r.status_code == 400 and _codigo(r) == "credencial-ambigua"

    # Origin presente e fora da lista: conferido também com Bearer.
    r = movel.client.post("/api/v1/auth/logout", headers={**_bearer(token), "Origin": "https://malicioso.test"})
    assert _codigo(r) == "origem-recusada"

    # Inatividade (60 min) e duração máxima (12 h): as mesmas regras do navegador.
    movel.relogio.avancar(minutes=61)
    assert _codigo(movel.client.get("/api/v1/me", headers=_bearer(token))) == "sessao-expirada"
    token = _login_movel(movel, segredo)
    for _ in range(12):
        movel.relogio.avancar(minutes=59)
        assert movel.client.get("/api/v1/me", headers=_bearer(token)).status_code == 200
    movel.relogio.avancar(minutes=12)
    assert _codigo(movel.client.get("/api/v1/me", headers=_bearer(token))) == "sessao-expirada"


def test_cliente_movel_sessao_revogada_pelo_site(movel: Ambiente) -> None:
    segredo, _ = movel.conta_completa()
    navegador = movel.client.cookies.get(COOKIE)
    assert navegador
    movel.client.cookies.clear()
    token = _login_movel(movel, segredo)
    [app] = [s for s in movel.client.get("/api/v1/auth/sessoes", headers=_bearer(token)).json() if s["atual"]]

    # O site (cookie e Origin) revoga a sessão do app.
    r = movel.client.delete(f"/api/v1/auth/sessoes/{app['id']}", headers={"Cookie": f"{COOKIE}={navegador}"})
    assert r.status_code == 204, r.text
    assert _codigo(movel.client.get("/api/v1/me", headers=_bearer(token))) == "nao-autenticado"


def test_cliente_movel_cinco_erros_revogam_a_pre_sessao(movel: Ambiente) -> None:
    segredo, _ = movel.conta_completa()
    _como_app(movel)
    movel.relogio.avancar(seconds=30)
    pre = movel.client.post("/api/v1/auth/login", json={"email": EMAIL, "senha": SENHA}, headers=MOVEL).json()["token"]
    for _ in range(4):
        r = movel.client.post("/api/v1/auth/mfa/verificar", json={"codigo": "000000"}, headers=_bearer(pre))
        assert _codigo(r) == "codigo-mfa-invalido"
    r = movel.client.post("/api/v1/auth/mfa/verificar", json={"codigo": "000000"}, headers=_bearer(pre))
    assert _codigo(r) == "muitas-tentativas"
    r = movel.client.post("/api/v1/auth/mfa/verificar", json={"codigo": movel.codigo(segredo)}, headers=_bearer(pre))
    assert _codigo(r) == "nao-autenticado"
    r = movel.client.post("/api/v1/auth/login", json={"email": EMAIL, "senha": SENHA}, headers=MOVEL)
    assert _codigo(r) == "muitas-tentativas"


def test_identidade_ou_banco_nao_configurados(legado_engine: Engine, papel_app: tuple[str, str]) -> None:
    corpo = {"email": EMAIL, "senha": SENHA}
    url = como_app(legado_engine.url, papel_app)
    with _client(Configuracao(database_url=url, origens=(ORIGEM,))) as client:
        assert _codigo(client.post("/api/v1/auth/login", json=corpo)) == "identidade-nao-configurada"
    with _client(Configuracao(database_url=None, origens=(ORIGEM,))) as client:
        assert _codigo(client.post("/api/v1/auth/login", json=corpo)) == "banco-nao-configurado"


def test_log_nao_tem_query_nem_corpo(amb: Ambiente, capsys: pytest.CaptureFixture[str]) -> None:
    capsys.readouterr()
    amb.client.post("/api/v1/auth/login", json={"email": EMAIL, "senha": SENHA})
    [linha] = [json.loads(x) for x in capsys.readouterr().out.splitlines() if x.startswith("{")]
    assert (linha["rota"], linha["status"]) == ("/api/v1/auth/login", 401)
    assert EMAIL not in json.dumps(linha) and SENHA not in json.dumps(linha)


def test_data_nascimento_no_limite(amb: Ambiente) -> None:
    hoje = amb.relogio.agora.date()
    dezoito = date(hoje.year - 18, hoje.month, hoje.day if (hoje.month, hoje.day) != (2, 29) else 28)
    amb.cadastrar(nascimento=dezoito.isoformat())
    assert amb.sql("SELECT count(*) FROM app.usuario") == [(1,)]


# --- Concorrência (#131, X1 a X3) --------------------------------------------------------------------------------


def _servico(amb: Ambiente, db: Session) -> Identidade:
    estado = amb.client.app.state  # type: ignore[attr-defined]
    return Identidade(db, estado.config.identidade, estado.email, amb.relogio)


def _token(amb: Ambiente) -> str:
    token = amb.client.cookies.get(COOKIE)
    assert token is not None
    return token


def _alterar_com_espera_curta(amb: Ambiente, token: str) -> None:
    """Altera a linha da sessão noutra transação, desistindo em 1 s se ela estiver travada."""
    with amb.engine.begin() as conn:
        conn.execute(text("SET LOCAL lock_timeout = '1s'"))
        conn.execute(
            text("UPDATE app.sessao_usuario SET estado = estado WHERE token_sha256 = :t"), {"t": tokens.resumo(token)}
        )


def _uso(amb: Ambiente, token: str) -> object:
    return amb.sql("SELECT ultimo_uso_em FROM app.sessao_usuario WHERE token_sha256 = :t", t=tokens.resumo(token))[0][0]


def test_sessao_completa_nao_trava_a_linha(amb: Ambiente) -> None:
    amb.conta_completa()
    token = _token(amb)
    with Session(amb.engine) as db:
        _servico(amb, db).autenticar(token)
        _alterar_com_espera_curta(amb, token)  # sem lock: não espera a transação aberta acima
    antes = _uso(amb, token)
    amb.relogio.avancar(seconds=59)
    assert amb.client.get("/api/v1/me").status_code == 200
    assert _uso(amb, token) == antes  # menos de 60 s: o uso não é gravado


def test_registro_de_uso_nao_espera(amb: Ambiente) -> None:
    amb.conta_completa()
    token = _token(amb)
    amb.relogio.avancar(seconds=60)
    with Session(amb.engine) as primeira, Session(amb.engine) as segunda:
        assert _servico(amb, primeira).autenticar(token).sessao.ultimo_uso_em == amb.relogio.agora
        # A primeira trava a linha ao gravar o uso; a segunda pula a gravação, sem esperar.
        segunda.execute(text("SET LOCAL lock_timeout = '1s'"))
        assert _servico(amb, segunda).autenticar(token).sessao.ultimo_uso_em < amb.relogio.agora
        segunda.commit()
        primeira.commit()
    assert _uso(amb, token) == amb.relogio.agora


def test_pre_sessao_continua_travando(amb: Ambiente) -> None:
    amb.cadastrar()
    amb.confirmar()
    assert amb.login() == "configurar_mfa"
    token = _token(amb)
    with Session(amb.engine) as db:
        _servico(amb, db).autenticar(token, ("pendente_mfa",))
        with pytest.raises(OperationalError, match="lock"):
            _alterar_com_espera_curta(amb, token)


def test_requisicoes_simultaneas_da_mesma_sessao(amb: Ambiente) -> None:
    """Regressão do C1, pelo uvicorn: 60 requisições da mesma sessão, mais que o pool (20), sem travar.

    Antes da #131, cada requisição segurava o lock da sessão e uma conexão enquanto esperava uma thread, e a API
    parava até o pool desistir. O relógio avança 60 s antes, para todas tentarem gravar o uso ao mesmo tempo."""
    import asyncio
    import socket
    import threading
    import time

    import uvicorn

    amb.conta_completa()
    token = _token(amb)
    amb.relogio.avancar(seconds=60)
    app = amb.client.app
    with socket.socket() as livre:
        livre.bind(("127.0.0.1", 0))
        porta = livre.getsockname()[1]
    servidor = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=porta, log_level="warning"))
    linha = threading.Thread(target=servidor.run, daemon=True)
    linha.start()

    async def disparar() -> list[int]:
        limites = httpx.Limits(max_connections=60)
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{porta}", limits=limites, timeout=60) as http:
            respostas = await asyncio.gather(
                *(http.get("/api/v1/me", headers={"Cookie": f"{COOKIE}={token}"}) for _ in range(60))
            )
        return [r.status_code for r in respostas]

    try:
        for _ in range(100):
            if servidor.started:
                break
            time.sleep(0.05)
        inicio = time.perf_counter()
        status = asyncio.run(disparar())
        duracao = time.perf_counter() - inicio
    finally:
        servidor.should_exit = True
        linha.join(timeout=10)
    assert status == [200] * 60
    assert duracao < 10
    assert _uso(amb, token) == amb.relogio.agora
