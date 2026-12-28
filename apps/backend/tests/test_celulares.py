"""Celular confiável: a digital do app no lugar do código do MFA (#287; proposta A6; ADR 0011, adendo).

O papel do app é feito aqui com uma chave EC P-256 em memória. Contas e dados são sintéticos.
"""

from __future__ import annotations

import base64
import hashlib
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Any

import httpx
import pytest
import test_api_dojos
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from test_api_dojos import SENHA, V1, Mundo, Pessoa, _codigo
from test_api_privacidade import _conceder_pelo, _menor_com_responsavel, _nova_janela, _revogar_pelo
from test_mfa_reiniciar import ComMfa, _com_mfa, _reiniciar, _totp

from senpai_backend.identidade import celulares

mundo = test_api_dojos.mundo
MOVEL = {"X-Senpai-Cliente": "senpai-mobile"}
DIAS_30 = timedelta(days=30)


def _b64(dados: bytes) -> str:
    return base64.b64encode(dados).decode("ascii")


def _publica(chave: ec.EllipticCurvePrivateKey) -> str:
    der = chave.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return _b64(der)


@dataclass
class App:
    """O app num celular: sem cookie, sem Origin, com o token no cabeçalho e uma chave própria."""

    m: Mundo
    conta: ComMfa
    chave: ec.EllipticCurvePrivateKey = field(default_factory=lambda: ec.generate_private_key(ec.SECP256R1()))
    token: str = ""
    id: str = ""

    def __post_init__(self) -> None:
        self.client = TestClient(self.m.app, base_url="https://testserver")

    def chamar(self, metodo: str, caminho: str, corpo: Any = None, movel: bool = True) -> httpx.Response:
        cabecalhos = {**(MOVEL if movel else {}), "Authorization": f"Bearer {self.token}"}
        return self.client.request(metodo, V1 + caminho, json=corpo, headers=cabecalhos)

    def senha(self) -> App:
        corpo = {"email": self.conta.pessoa.email, "senha": SENHA}
        r = self.client.post(f"{V1}/auth/login", json=corpo, headers=MOVEL)
        assert r.status_code == 200 and r.json()["etapa"] == "verificar_mfa", r.text
        self.token = r.json()["token"]
        return self

    def codigo(self, codigo: str | None = None) -> App:
        r = self.chamar("POST", "/auth/mfa/verificar", {"codigo": codigo or _totp(self.m, self.conta.segredo)})
        assert r.status_code == 200, r.text
        self.token = r.json()["token"]
        return self

    def assinar(self, texto: str) -> str:
        return _b64(self.chave.sign(texto.encode("utf-8"), ec.ECDSA(hashes.SHA256())))

    def corpo(self, **outros: Any) -> dict[str, Any]:
        """O registro como o app monta, com os textos escritos aqui e não pelo código do servidor."""
        publica = outros.pop("chave_publica", _publica(self.chave))
        resumo = hashlib.sha256(self.token.encode("utf-8")).hexdigest()
        assinatura = self.assinar(f"senpai-celular-v1\nregistrar\n{resumo}\n{publica}")
        return {"nome": "Motorola Edge", "chave_publica": publica, "assinatura": assinatura, **outros}

    def registrar(self, **outros: Any) -> httpx.Response:
        r = self.chamar("POST", "/me/celulares", self.corpo(**outros))
        if r.status_code == 201:
            self.id = r.json()["id"]
        return r

    def desafio(self, celular: str | None = None) -> httpx.Response:
        return self.chamar("POST", "/auth/mfa/celular/desafio", {"celular_id": celular or self.id})

    def pedir(self) -> str:
        r = self.desafio()
        assert r.status_code == 200, r.text
        desafio: str = r.json()["desafio"]
        return desafio

    def entrar(self, desafio: str, assinatura: str | None = None, celular: str | None = None) -> httpx.Response:
        assinada = assinatura or self.assinar(f"senpai-celular-v1\nentrar\n{self.id}\n{desafio}")
        corpo = {"celular_id": celular or self.id, "assinatura": assinada}
        return self.chamar("POST", "/auth/mfa/celular/verificar", corpo)

    def digital(self) -> App:
        r = self.senha().entrar(self.pedir())
        assert r.status_code == 200, r.text
        self.token = r.json()["token"]
        return self


@pytest.fixture
def app(mundo: Mundo) -> App:
    """Um celular já registrado, na sessão aberta com o código."""
    a = App(mundo, _com_mfa(mundo, "kendoca"))
    mundo.app.state.config = replace(mundo.app.state.config, cliente_mobile=True)
    assert a.senha().codigo().registrar().status_code == 201
    return a


def _outro(app: App) -> App:
    return App(app.m, app.conta)


def _acoes(app: App) -> list[str]:
    linhas = app.m.sql(
        "SELECT acao FROM app.auditoria WHERE alvo_id = :u AND acao LIKE 'identidade.celular%' ORDER BY em, id",
        u=app.conta.pessoa.id,
    )
    return [acao.removeprefix("identidade.") for (acao,) in linhas]


def _tentativas(app: App) -> int:
    resumo = hashlib.sha256(app.token.encode("utf-8")).hexdigest()
    valor: int = app.m.sql("SELECT tentativas_mfa FROM app.sessao_usuario WHERE token_sha256 = :t", t=resumo)[0][0]
    return valor


# --- Formato ----------------------------------------------------------------------------------------------------

# Vetor fixo, para o servidor e o app não divergirem. Serve para conferir: a ECDSA assina diferente a cada vez.
VETOR_CHAVE = "MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEaShWfwqmNkcYG6x+h7/I0DeYFAKEoOubJrQos8ndo7b6EbpA2eVVEefw4smFWsuZ39eLD+ibIcU9FUoKfRcNgQ=="
VETOR_ID = uuid.UUID("0b8f6f2e-6c1d-4f0a-9a53-2f4f1c7d9e10")
VETOR_DESAFIO = "AAAAAAAAAAAAAAAAAAAAA-_bbbbbbbbbbbbbbbbbbbb"
VETOR_TOKEN = "token-de-exemplo-do-vetor"
VETOR_ENTRAR = "MEUCIHgsDfJIXDcsGMemPnuCUuL/SUlv/+H9ZHX8JiqacPK8AiEAuPCEEgCYtkuav2harO8vjwt+BZ7x4olRzHn66jfVEdM="
VETOR_REGISTRAR = "MEQCIEUrCFyfQuKcNjZzWBtOfpnetx9DI1I9sE2tUM0j78GGAiBGNZdZR4E35xCCylpk621c3Vse/dSOBWeCZyQ0VO5HAA=="


def test_vetor_fixo() -> None:
    chave = celulares.ler_chave(VETOR_CHAVE)
    assert chave is not None and len(chave) == 91
    entrar = celulares.texto_entrar(VETOR_ID, VETOR_DESAFIO)
    registrar = celulares.texto_registrar(hashlib.sha256(VETOR_TOKEN.encode()).hexdigest(), VETOR_CHAVE)
    assert entrar == f"senpai-celular-v1\nentrar\n{VETOR_ID}\n{VETOR_DESAFIO}".encode()
    assert celulares.conferir(chave, VETOR_ENTRAR, entrar)
    assert celulares.conferir(chave, VETOR_REGISTRAR, registrar)
    assert not celulares.conferir(chave, VETOR_REGISTRAR, entrar)
    assert not celulares.conferir(chave, VETOR_ENTRAR, entrar + b"\n")


def _comprimida() -> str:
    """A mesma curva com o ponto comprimido: é outra forma da chave, e não a do contrato."""
    der = serialization.load_der_public_key(base64.b64decode(VETOR_CHAVE))
    assert isinstance(der, ec.EllipticCurvePublicKey)
    ponto = der.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.CompressedPoint)
    return _b64(bytes.fromhex("3039301306072a8648ce3d020106082a8648ce3d030107032200") + ponto)


@pytest.mark.parametrize(
    "texto",
    [
        "",
        "não é base64",
        "AAAA",
        VETOR_CHAVE.rstrip("="),
        VETOR_CHAVE[:64] + "\n" + VETOR_CHAVE[64:],
        _b64(base64.b64decode(VETOR_CHAVE) + b"\x00"),
        _publica(ec.generate_private_key(ec.SECP384R1())),
        _comprimida(),
    ],
)
def test_chave_recusada(texto: str) -> None:
    assert celulares.ler_chave(texto) is None


# --- Registro ---------------------------------------------------------------------------------------------------


@pytest.mark.postgres
def test_fluxo_completo(app: App) -> None:
    pessoa = app.conta.pessoa
    aviso = app.m.ultimo_email(pessoa.email)
    assert aviso["Subject"] == celulares.ASSUNTO and "Motorola Edge" in aviso.get_content()
    assert "configurações do app" in aviso.get_content() and "Conta > Perfil" in aviso.get_content()

    app.digital()
    assert app.chamar("GET", "/me").json()["email"] == pessoa.email
    # O site lista sem a chave.
    [celular] = pessoa.get("/me/celulares").json()
    assert set(celular) == {"id", "nome", "criado_em", "ultimo_uso_em", "expira_em"}
    assert celular["id"] == app.id and celular["ultimo_uso_em"] is not None
    validade = datetime.fromisoformat(celular["expira_em"]) - datetime.fromisoformat(celular["criado_em"])
    assert validade == DIAS_30
    assert _acoes(app) == ["celular_registrado", "celular_aceito"]
    fatores = app.m.sql("SELECT DISTINCT fator FROM app.sessao_usuario WHERE estado = 'ativa'")
    assert {f for (f,) in fatores} == {"codigo", "celular"}


@pytest.mark.postgres
def test_registro_exige_o_codigo_recente(app: App) -> None:
    m = app.m
    novo = _outro(app)
    m.relogio.agora += timedelta(minutes=5)
    novo.senha().codigo()
    m.relogio.agora += timedelta(minutes=10, seconds=1)
    assert _codigo(novo.registrar()) == "confirmacao-antiga"
    # Aberta com código de recuperação, com o celular, ou antes desta versão (fator nulo).
    novo.senha().codigo(app.conta.codigos[0])
    assert _codigo(novo.registrar()) == "confirmacao-antiga"
    novo.token = app.digital().token
    assert _codigo(novo.registrar()) == "confirmacao-antiga"
    novo.senha().codigo()
    m.sql("UPDATE app.sessao_usuario SET fator = NULL")
    assert _codigo(novo.registrar()) == "confirmacao-antiga"
    assert len(app.conta.pessoa.get("/me/celulares").json()) == 1


@pytest.mark.postgres
def test_registro_recusa_corpo_invalido(app: App) -> None:
    novo = _outro(app)
    novo.senha().codigo()
    outra = _publica(ec.generate_private_key(ec.SECP256R1()))
    casos: list[dict[str, Any]] = [
        novo.corpo(nome="  "),
        novo.corpo(nome="Moto\nEdge"),
        novo.corpo(nome="x" * 61),
        novo.corpo(chave_publica="AAAA"),
        novo.corpo(chave_publica=outra),  # assinada por quem não tem essa chave
        novo.corpo(assinatura="###"),
        app.corpo() | {"chave_publica": _publica(novo.chave)},
    ]
    for corpo in casos:
        r = novo.chamar("POST", "/me/celulares", corpo)
        assert (r.status_code, _codigo(r)) == (422, "entrada-invalida"), corpo
    # A assinatura de um registro só vale na sessão em que foi feita.
    corpo = novo.corpo()
    novo.senha().codigo()
    assert _codigo(novo.chamar("POST", "/me/celulares", corpo)) == "entrada-invalida"
    assert novo.registrar(nome="  Moto  ").json()["nome"] == "Moto"


@pytest.mark.postgres
def test_mesma_chave_limite_e_substituicao(app: App) -> None:
    pessoa = app.conta.pessoa
    primeiro = pessoa.get("/me/celulares").json()[0]
    outros = [_outro(app) for _ in range(3)]
    for a in outros[:2]:
        assert a.senha().codigo().registrar().status_code == 201
    quarto = outros[2]
    quarto.senha().codigo()
    assert _codigo(quarto.registrar()) == "limite-de-celulares"
    # `substitui_id` que não vale é ignorado: o limite continua.
    assert _codigo(quarto.registrar(substitui_id=str(uuid.uuid4()))) == "limite-de-celulares"

    # A mesma chave, com a conta cheia: o registro que já existe, sem mudar a validade.
    app.senha().codigo()
    r = app.registrar(nome="Outro nome", substitui_id=app.id)
    assert r.status_code == 201
    assert r.json() == {c: primeiro[c] for c in ("id", "nome", "criado_em", "expira_em")}

    # A substituição libera a vaga e encerra as sessões do celular anterior.
    anterior = outros[0]
    assert quarto.registrar(substitui_id=anterior.id).status_code == 201
    ids = {c["id"] for c in pessoa.get("/me/celulares").json()}
    assert ids == {app.id, outros[1].id, quarto.id}
    assert _codigo(anterior.chamar("GET", "/me")) == "nao-autenticado"

    # Vencido, o registro sai da lista e a mesma chave cria outro.
    app.m.relogio.agora += DIAS_30
    antigo = app.id
    assert _codigo(app.senha().desafio()) == "celular-nao-encontrado"
    app.codigo()
    assert app.chamar("GET", "/me/celulares").json() == []
    assert app.registrar().status_code == 201 and app.id != antigo


# --- Entrada ----------------------------------------------------------------------------------------------------


@pytest.mark.postgres
def test_desafio_de_uso_unico(app: App) -> None:
    app.senha()
    assert _codigo(app.entrar("x" * 43)) == "desafio-vencido"  # não foi pedido
    r = app.desafio()
    assert len(r.json()["desafio"]) == 43 and "=" not in r.json()["desafio"]
    # Vencido.
    app.m.relogio.agora += timedelta(minutes=2)
    assert _codigo(app.entrar(r.json()["desafio"])) == "desafio-vencido"
    assert _tentativas(app) == 0
    # Trocado por um novo: a assinatura do antigo não confere e gasta o novo.
    antigo, novo = app.pedir(), app.pedir()
    assert _codigo(app.entrar(antigo)) == "assinatura-invalida"
    assert _codigo(app.entrar(novo)) == "desafio-vencido"
    # O de outra pré-sessão também não.
    alheio = _outro(app)
    alheio.id, alheio.chave = app.id, app.chave
    de_fora = alheio.senha().pedir()
    app.pedir()
    assert _codigo(app.entrar(de_fora)) == "assinatura-invalida"
    assert _tentativas(app) == 2
    # Usado, com a sessão já aberta: a pré-sessão acabou.
    desafio = app.pedir()
    assert app.entrar(desafio).status_code == 200
    assert _codigo(app.entrar(desafio)) == "nao-autenticado"


@pytest.mark.postgres
def test_assinatura_errada_conta_com_os_codigos(app: App) -> None:
    segundo = _outro(app)
    assert segundo.senha().codigo().registrar().status_code == 201
    app.senha()
    resumo = hashlib.sha256(app.token.encode("utf-8")).hexdigest()
    erradas: list[Callable[[str], httpx.Response]] = [
        lambda d: app.entrar(d, segundo.assinar(f"senpai-celular-v1\nentrar\n{app.id}\n{d}")),  # outra chave
        lambda d: app.entrar(d, celular=segundo.id),  # outro celular da conta
        lambda d: app.entrar(d, app.assinar(f"senpai-celular-v1\nregistrar\n{resumo}\n{_publica(app.chave)}")),
        lambda d: app.entrar(d, "malformada"),
    ]
    for n, errar in enumerate(erradas[:3], start=1):
        r = errar(app.pedir())
        assert (r.status_code, _codigo(r)) == (401, "assinatura-invalida")
        assert _tentativas(app) == n
    r = app.chamar("POST", "/auth/mfa/verificar", {"codigo": "000000"})
    assert _codigo(r) == "codigo-mfa-invalido" and _tentativas(app) == 4
    assert _codigo(erradas[3](app.pedir())) == "muitas-tentativas"
    assert _codigo(app.desafio()) == "nao-autenticado"
    assert _acoes(app).count("celular_recusado") == 4


@pytest.mark.postgres
def test_usar_o_codigo_na_mesma_pre_sessao(app: App) -> None:
    app.senha().pedir()
    app.codigo()
    assert app.chamar("GET", "/me").status_code == 200


@pytest.mark.postgres
def test_celular_removido_no_meio_e_de_outra_conta(app: App) -> None:
    outra = _com_mfa(app.m, "outra")
    alheio = App(app.m, outra)
    assert _codigo(alheio.senha().desafio(app.id)) == "celular-nao-encontrado"
    assert _codigo(outra.pessoa.delete(f"/me/celulares/{app.id}")) == "celular-nao-encontrado"
    desafio = app.senha().pedir()
    assert app.conta.pessoa.delete(f"/me/celulares/{app.id}").status_code == 204
    assert _codigo(app.entrar(desafio)) == "celular-nao-encontrado"
    assert _codigo(app.desafio()) == "celular-nao-encontrado"
    assert _tentativas(app) == 0
    assert _codigo(app.conta.pessoa.delete(f"/me/celulares/{app.id}")) == "celular-nao-encontrado"


@pytest.mark.postgres
def test_remover_encerra_as_sessoes_do_celular(app: App) -> None:
    registro, digital = app.token, app.digital().token
    sem_celular = _outro(app).senha().codigo()
    # Pelo app, a sessão que pede continua; a que registrou o celular termina.
    assert app.chamar("DELETE", f"/me/celulares/{app.id}").status_code == 204
    assert app.chamar("GET", "/me").status_code == 200 and app.token == digital
    app.token = registro
    assert _codigo(app.chamar("GET", "/me")) == "nao-autenticado"
    assert sem_celular.chamar("GET", "/me").status_code == 200
    assert _acoes(app)[-1] == "celular_removido"


@pytest.mark.postgres
def test_so_o_app(app: App) -> None:
    # O site, com o cookie, não registra nem pede o desafio.
    pessoa, corpo = app.conta.pessoa, {"celular_id": app.id, "assinatura": "AAAA"}
    assert _codigo(pessoa.post("/me/celulares", app.corpo())) == "so-no-app"
    r = pessoa.post("/auth/login", {"email": pessoa.email, "senha": SENHA})
    assert r.status_code == 200, r.text
    for caminho in ("/auth/mfa/celular/desafio", "/auth/mfa/celular/verificar"):
        assert _codigo(pessoa.post(caminho, corpo)) == "so-no-app"
    # Sem o cabeçalho do app, ou com o modo desligado, o token dele nem é aceito.
    app.senha()
    r = app.chamar("POST", "/auth/mfa/celular/desafio", {"celular_id": app.id}, movel=False)
    assert _codigo(r) == "nao-autenticado"
    app.m.app.state.config = replace(app.m.app.state.config, cliente_mobile=False)
    assert _codigo(app.desafio()) == "nao-autenticado"


@pytest.mark.postgres
def test_reautenticacao_nao_aceita_a_assinatura(app: App) -> None:
    app.digital()
    assinatura = app.assinar(f"senpai-celular-v1\nentrar\n{app.id}\n{'x' * 43}")
    for codigo in (assinatura, assinatura[:20]):
        r = app.chamar("POST", "/me/exclusao", {"senha": SENHA, "codigo": codigo})
        assert r.status_code in (403, 422), r.text
    assert app.chamar("GET", "/me").status_code == 200


# --- Remoção de todos -------------------------------------------------------------------------------------------


def _redefinir(app: App) -> None:
    email = app.conta.pessoa.email
    c = app.m.cliente()
    assert c.post(f"{V1}/auth/recuperacao", json={"email": email}).status_code == 202
    corpo = {"token": app.m.token(email), "nova_senha": "Outra-Senha-Forte-2026"}
    r = c.post(f"{V1}/auth/recuperacao/concluir", json=corpo)
    assert r.status_code in (200, 204), r.text


def _reiniciar_mfa(app: App) -> None:
    assert _reiniciar(app.conta.pessoa, _totp(app.m, app.conta.segredo)).status_code == 204


def _suspender(app: App) -> None:
    admin = app.m.pessoa("admin", admin=True)
    r = admin.post(f"/admin/usuarios/{app.conta.pessoa.id}/suspender", {"motivo": "seguranca"})
    assert r.status_code == 200, r.text


def _pedir_exclusao(app: App) -> None:
    corpo = {"senha": SENHA, "codigo": _totp(app.m, app.conta.segredo)}
    assert app.conta.pessoa.post("/me/exclusao", corpo).status_code == 202


@pytest.mark.postgres
@pytest.mark.parametrize("acao", [_redefinir, _reiniciar_mfa, _suspender, _pedir_exclusao])
def test_removem_todos(app: App, acao: Callable[[App], None]) -> None:
    assert _outro(app).senha().codigo().registrar().status_code == 201
    acao(app)
    situacoes = app.m.sql("SELECT removido_em IS NOT NULL FROM app.celular_confiavel")
    assert situacoes == [(True,), (True,)]
    assert _acoes(app).count("celulares_removidos") == 1
    assert _codigo(app.chamar("GET", "/me")) in ("nao-autenticado", "conta-suspensa")


@pytest.mark.postgres
def test_suspensao_pelo_responsavel_remove(mundo: Mundo) -> None:
    _nova_janela(mundo)
    responsavel = mundo.pessoa("responsavel")
    admin = mundo.pessoa("admin", admin=True)
    dojo = test_api_dojos._dojo(mundo, admin, "a")
    menor: Pessoa = _menor_com_responsavel(mundo, "menor", responsavel).pessoa
    mundo.convidar(dojo.gestor, dojo.id, menor, "kendoca")
    mundo.sql(
        "INSERT INTO app.celular_confiavel (usuario_id, nome, chave_publica, expira_em) "
        "VALUES (:u, 'Moto', decode(repeat('00', 91), 'hex'), now() + interval '10 years')",
        u=menor.id,
    )
    r = _conceder_pelo(responsavel, menor, dojo.id, "servico")
    assert r.status_code == 201, r.text
    assert _revogar_pelo(responsavel, menor, dojo.id, r.json()["id"]).status_code == 204
    assert mundo.sql("SELECT removido_em IS NOT NULL FROM app.celular_confiavel") == [(True,)]
