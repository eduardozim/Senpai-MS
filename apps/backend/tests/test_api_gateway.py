"""Fonte RTSP pelo gateway MediaMTX (F08-08b, #233; ADR 0016, decisões G4, G5, B2 a B8 e B11).

A unidade cobre a configuração, a validação do endereço, o token e o cliente da API de controle contra um servidor HTTP
local que faz o papel do MediaMTX. A API, contra o PostgreSQL, usa o gateway falso de `gateway_falso`.
"""

from __future__ import annotations

import base64
import ipaddress
import json
import threading
import time
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, ClassVar

import pytest
import test_api_midia
from fastapi.testclient import TestClient
from gateway_falso import CONFIG, ENDERECO, SEGREDO, SENHA_CELULAR, GatewayFalso, ligar
from poses_sinteticas import quadro
from test_api_dojos import V1, Pessoa, _codigo
from test_api_midia import Midia, _acoes, _sessao, consentir
from test_api_transmissoes import _fechado, _trocar, _url, abrir, lote, transmitir

from senpai_backend.api import config as config_api
from senpai_backend.api.app import create_app
from senpai_backend.api.rotas import transmissoes as rotas
from senpai_backend.identidade.chaves import Chaves
from senpai_backend.midia import gateway

mundo = test_api_midia.mundo
cen = test_api_midia.cen

REDES = (ipaddress.IPv4Network("192.168.50.0/24"), ipaddress.IPv4Network("10.1.0.0/16"))
AGORA = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)


# --- Configuração ------------------------------------------------------------------------------------------------


def _env(**valores: str) -> dict[str, str]:
    base = {
        gateway.API_ENV: "http://gateway:9997",
        gateway.SEGREDO_ENV: SEGREDO,
        gateway.REDES_ENV: "192.168.50.0/24, 10.1.0.0/16",
    }
    return {chave: valor for chave, valor in (base | valores).items() if valor != "-"}


def test_configuracao() -> None:
    assert gateway.carregar({}) is None
    config = gateway.carregar(_env())
    assert config is not None
    assert config.api == "http://gateway:9997" and config.redes == REDES and config.whep == gateway.WHEP_PADRAO
    assert SEGREDO not in repr(config)
    assert gateway.carregar(_env(**{gateway.WHEP_ENV: "http://192.168.50.2:8889/"})).whep == "http://192.168.50.2:8889"  # type: ignore[union-attr]
    # A configuração da API lê o gateway junto.
    assert config_api.carregar(_env()).gateway == config

    invalidos = [
        _env(**{gateway.SEGREDO_ENV: "-"}),  # as três juntas
        _env(**{gateway.REDES_ENV: "-"}),
        _env(**{gateway.SEGREDO_ENV: "curto"}),
        _env(**{gateway.SEGREDO_ENV: "s" * 39 + ":"}),
        _env(**{gateway.SEGREDO_ENV: "ç" * 40}),
        _env(**{gateway.API_ENV: "ftp://gateway:9997"}),
        _env(**{gateway.API_ENV: "http://gateway:9997/v3"}),
        _env(**{gateway.API_ENV: "http://u:p@gateway:9997"}),
        _env(**{gateway.API_ENV: "http://gateway:9997?x=1"}),
        _env(**{gateway.WHEP_ENV: "http://:8889"}),
        _env(**{gateway.REDES_ENV: "rede"}),
        _env(**{gateway.REDES_ENV: "192.168.50.1/24"}),  # bits de host
        _env(**{gateway.REDES_ENV: "8.8.8.0/24"}),  # pública
        _env(**{gateway.REDES_ENV: "127.0.0.0/8"}),
        _env(**{gateway.REDES_ENV: "169.254.0.0/16"}),
        _env(**{gateway.REDES_ENV: "fd00::/8"}),
        _env(**{gateway.REDES_ENV: " , "}),
    ]
    for env in invalidos:
        with pytest.raises(gateway.ConfigGatewayError) as erro:
            gateway.carregar(env)
        assert SEGREDO not in str(erro.value)
    # Sem máscara, um IP só (/32) também serve.
    sem_mascara = gateway.carregar(_env(**{gateway.REDES_ENV: "192.168.50.7"}))
    assert sem_mascara is not None and sem_mascara.redes == (ipaddress.IPv4Network("192.168.50.7/32"),)


# --- Endereço ----------------------------------------------------------------------------------------------------


def test_endereco_aceito() -> None:
    assert gateway.validar_endereco(ENDERECO, REDES) == ENDERECO
    assert gateway.validar_endereco("rtsp://u:p@10.1.2.3/live", REDES) == "rtsp://u:p@10.1.2.3:554/live"
    assert gateway.validar_endereco("rtsp://u:p@10.1.2.3:1024", REDES) == "rtsp://u:p@10.1.2.3:1024"
    assert gateway.validar_endereco("rtsp://u%40x:p%3Aq@10.1.2.3:65535/a/b_c.d~e", REDES).endswith(":65535/a/b_c.d~e")
    assert gateway.validar_endereco(f"rtsp://{'u' * 128}:{'p' * 128}@10.1.2.3/", REDES)


@pytest.mark.parametrize(
    ("endereco", "normalizado"),
    [
        # Câmera IP sem usuário e senha (F08-08e, #244).
        ("rtsp://192.168.50.10:8554/live", "rtsp://192.168.50.10:8554/live"),
        ("rtsp://192.168.50.10", "rtsp://192.168.50.10:554"),
        # Caminho com parâmetros, com e sem usuário e senha.
        ("rtsp://192.168.50.10/cam/realmonitor?channel=1&subtype=0", None),
        ("rtsp://u:p@192.168.50.10/cam/realmonitor?channel=1&subtype=0", None),
        ("rtsp://192.168.50.10/?" + "a" * 198, None),  # 200 no total, o limite
    ],
)
def test_endereco_sem_senha_e_com_parametros(endereco: str, normalizado: str | None) -> None:
    esperado = normalizado or endereco.replace("192.168.50.10/", "192.168.50.10:554/")
    assert gateway.validar_endereco(endereco, REDES) == esperado


@pytest.mark.parametrize(
    "endereco",
    [
        "http://u:p@192.168.50.10:8554/live",  # esquema
        "rtsp://u@192.168.50.10:8554/live",  # só o usuário
        "rtsp://@192.168.50.10:8554/live",  # `@` sem usuário nem senha
        "rtsp://:@192.168.50.10:8554/live",
        "rtsp://192.168.51.10:8554/live",  # sem senha, fora das redes
        "rtsp://8.8.8.8:8554/live",
        "rtsp://celular.local:8554/live",
        "rtsp://192.168.50.10:80/live",
        "rtsp://u:@192.168.50.10:8554/live",
        "rtsp://:p@192.168.50.10:8554/live",
        "rtsp://u:p@celular.local:8554/live",  # nome de host
        "rtsp://u:p@192.168.50.10.nip.io:8554/live",
        "rtsp://u:p@3232248330:8554/live",  # IP em decimal
        "rtsp://u:p@192.168.050.010:8554/live",  # zeros à esquerda
        "rtsp://u:p@[fd00::1]:8554/live",  # IPv6
        "rtsp://u:p@8.8.8.8:8554/live",  # pública
        "rtsp://u:p@192.168.51.10:8554/live",  # fora das redes
        "rtsp://u:p@192.168.50.10:80/live",  # porta baixa
        "rtsp://u:p@192.168.50.10:0/live",
        "rtsp://u:p@192.168.50.10:70000/live",
        "rtsp://u:p@192.168.50.10:porta/live",
        "rtsp://192.168.50.10:8554/live?",  # `?` sem parâmetros
        "rtsp://192.168.50.10:8554/live?a=1?b=2",  # dois `?`
        "rtsp://192.168.50.10:8554/live?url=http://x",  # caracteres fora da lista
        "rtsp://192.168.50.10:8554/live?a=%2F",
        "rtsp://192.168.50.10:8554/live?a=1@8.8.8.8",
        "rtsp://192.168.50.10:8554/live?" + "a" * 195,  # caminho e parâmetros, 201
        "rtsp://u:p?a=1@192.168.50.10:8554/live",  # `?` na senha, sem codificar
        "rtsp://u:p@192.168.50.10:8554/live#x",  # fragmento
        "rtsp://u:p@192.168.50.10:8554/li ve",  # espaço
        "rtsp://u:p@192.168.50.10:8554/live%2F..",  # codificação no caminho
        "rtsp://u:p@192.168.50.10:8554/" + "a" * 200,  # caminho longo
        "rtsp://u:p@x@192.168.50.10:8554/live",  # dois @
        "rtsp://u:p/q@192.168.50.10:8554/live",
        "rtsp://u:p%G1@192.168.50.10:8554/live",  # codificação inválida
        f"rtsp://{'u' * 129}:p@192.168.50.10/",  # usuário longo
        "rtsp://u:p@192.168.50.10:8554/livé",  # não ASCII
        "rtsp://u:p@192.168.50.10:8554/live\n",
        "rtsp://u:p@192.168.50.10:8554/" + "a" * 600,  # longo demais
    ],
)
def test_endereco_recusado(endereco: str) -> None:
    with pytest.raises(gateway.EnderecoRecusado) as erro:
        gateway.validar_endereco(endereco, REDES)
    assert str(erro.value) == ""  # a recusa nunca repete o endereço


def test_endereco_em_rede_proibida_dentro_da_declarada() -> None:
    # Uma rede declarada à mão (sem passar por `carregar`) que cobre loopback não abre loopback.
    with pytest.raises(gateway.EnderecoRecusado):
        gateway.validar_endereco("rtsp://u:p@127.0.0.1:8554/live", (ipaddress.IPv4Network("127.0.0.0/8"),))


# --- Caminho e token ---------------------------------------------------------------------------------------------


def test_caminho() -> None:
    t = uuid.uuid4()
    nome = gateway.nome_caminho(t, AGORA)
    assert nome == f"t-{t}-{int(AGORA.timestamp())}"
    assert gateway.ler_caminho(nome) == gateway.Caminho(nome, t, AGORA)
    for outro in ("live", f"t-{t}", f"t-{t}-x", f"t-{str(t).upper()}-1", f"x-{t}-1"):
        assert gateway.ler_caminho(outro) is None


def test_token() -> None:
    chaves, outras = Chaves(b"k" * 32), Chaves(b"o" * 32)
    leitura = gateway.Leitura(uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), "t-x", AGORA + timedelta(minutes=15))
    token = gateway.emitir_token(chaves.assinar_gateway, leitura)
    assert gateway.conferir_token(chaves.assinar_gateway, token, AGORA) == leitura
    assert gateway.conferir_token(chaves.assinar_gateway, token, leitura.expira) is None  # vencido
    assert gateway.conferir_token(outras.assinar_gateway, token, AGORA) is None  # outra chave
    corpo, _, assinatura = token.partition(".")
    adulterado = base64.urlsafe_b64encode(json.dumps({"v": 1, "c": "t-y"}).encode()).decode().rstrip("=")
    for ruim in ("", "sem-ponto", f"{corpo}.", f"{adulterado}.{assinatura}", f"{corpo}.{assinatura}x", "ç.ç", "a.b"):
        assert gateway.conferir_token(chaves.assinar_gateway, ruim, AGORA) is None
    # Versão desconhecida, mesmo assinada por nós.
    v2 = json.dumps(
        {
            "v": 2,
            "t": str(leitura.transmissao_id),
            "d": str(leitura.dojo_id),
            "u": str(leitura.usuario_id),
            "c": "t-x",
            "e": int(leitura.expira.timestamp()),
        },
        separators=(",", ":"),
    ).encode()
    token_v2 = f"{gateway._b64(v2)}.{gateway._b64(chaves.assinar_gateway(v2))}"
    assert gateway.conferir_token(chaves.assinar_gateway, token_v2, AGORA) is None


# --- Cliente da API de controle, contra um MediaMTX de mentira ---------------------------------------------------


class _MediaMTX(BaseHTTPRequestHandler):
    caminhos: ClassVar[dict[str, dict[str, Any]]] = {}
    pedidos: ClassVar[list[tuple[str, str, str | None]]] = []
    falhar: ClassVar[str | None] = None  # "500", "json" ou "lista"

    def log_message(self, *_: Any) -> None:  # sem barulho no stderr
        pass

    def _responder(self, status: int, corpo: Any = None, *, cru: bytes | None = None) -> None:
        dados = cru if cru is not None else (b"" if corpo is None else json.dumps(corpo).encode())
        self.send_response(status)
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def _tratar(self) -> None:
        tamanho = int(self.headers.get("Content-Length") or 0)
        corpo = json.loads(self.rfile.read(tamanho)) if tamanho else None
        self.pedidos.append((self.command, self.path, self.headers.get("Authorization")))
        esperado = "Basic " + base64.b64encode(f"senpai:{SEGREDO}".encode()).decode()
        if self.headers.get("Authorization") != esperado:
            self._responder(401)
            return
        if self.falhar == "500":
            self._responder(500)
            return
        acao, _, nome = self.path.removeprefix("/v3/config/paths/").partition("/")
        if self.command == "GET" and acao.startswith("list"):
            if self.falhar == "json":
                self._responder(200, cru=b"nao e json")
                return
            if self.falhar == "lista":
                self._responder(200, [1, 2])
                return
            pagina = int(self.path.split("page=")[1].split("&")[0])
            nomes = sorted(self.caminhos)
            itens = [{"name": n} for n in nomes[pagina * 2 : pagina * 2 + 2]] + ([7, {}] if pagina == 0 else [])
            self._responder(200, {"pageCount": (len(nomes) + 1) // 2, "items": itens})
        elif acao == "replace":
            if nome not in self.caminhos:
                self._responder(404)
                return
            self.caminhos[nome] = corpo
            self._responder(200, {"status": "ok"})
        elif acao == "add":
            if nome.startswith("recusar"):
                self._responder(400)
                return
            self.caminhos[nome] = corpo
            self._responder(200)
        elif acao == "delete":
            self._responder(200 if self.caminhos.pop(nome, None) is not None else 404)
        else:  # pragma: no cover - o cliente não pede outra coisa
            self._responder(400)

    do_GET = do_POST = do_DELETE = _tratar


@pytest.fixture
def mediamtx() -> Iterator[tuple[gateway.Gateway, type[_MediaMTX]]]:
    _MediaMTX.caminhos, _MediaMTX.pedidos, _MediaMTX.falhar = {}, [], None
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), _MediaMTX)
    linha = threading.Thread(target=servidor.serve_forever, daemon=True)
    linha.start()
    config = gateway.ConfigGateway(api=f"http://127.0.0.1:{servidor.server_port}", segredo=SEGREDO, redes=REDES)
    try:
        yield gateway.Gateway(config, tempo_limite=2), _MediaMTX
    finally:
        servidor.shutdown()
        servidor.server_close()


def test_cliente_da_api_de_controle(mediamtx: tuple[gateway.Gateway, type[_MediaMTX]]) -> None:
    cliente, servidor = mediamtx
    t = uuid.uuid4()
    vencido, vigente = (
        gateway.nome_caminho(t, AGORA - timedelta(seconds=1)),
        gateway.nome_caminho(t, AGORA + timedelta(hours=1)),
    )
    cliente.colocar(vencido, ENDERECO)  # replace dá 404, add cria
    cliente.colocar(vencido, ENDERECO.replace("Senha", "Outra"))  # replace troca a fonte
    assert servidor.caminhos[vencido] == {
        "source": ENDERECO.replace("Senha", "Outra"),
        "sourceOnDemand": True,
        "rtspTransport": "tcp",
        "maxReaders": 2,
    }
    cliente.colocar(vigente, ENDERECO)
    cliente.colocar("live", ENDERECO)
    assert sorted(cliente.nomes()) == sorted([vencido, vigente, "live", ""])  # um item sem nome não derruba
    assert [c.nome for c in gateway.caminhos_da(cliente, t)] == sorted([vencido, vigente])
    assert gateway.limpar(cliente, AGORA) == 1  # só o vencido; "live" fica
    assert sorted(servidor.caminhos) == sorted([vigente, "live"])
    gateway.soltar(cliente, t)
    assert list(servidor.caminhos) == ["live"]
    cliente.apagar("nao-existe")  # 404 conta como apagado
    with pytest.raises(gateway.GatewayIndisponivel):
        cliente.colocar("recusar", ENDERECO)
    for falha in ("500", "json", "lista"):
        servidor.falhar = falha
        with pytest.raises(gateway.GatewayIndisponivel):
            cliente.nomes()
    servidor.falhar = "500"
    with pytest.raises(gateway.GatewayIndisponivel):
        cliente.apagar("live")
    # A credencial é Basic com o usuário de serviço e o segredo; o endereço não vai na URL.
    assert all(ENDERECO not in caminho for _, caminho, _ in servidor.pedidos)
    errado = gateway.Gateway(dataclass_com_segredo(cliente, "x" * 40))
    servidor.falhar = None
    with pytest.raises(gateway.GatewayIndisponivel):
        errado.nomes()  # 401


def dataclass_com_segredo(cliente: gateway.Gateway, segredo: str) -> gateway.ConfigGateway:
    return gateway.ConfigGateway(api=cliente._base, segredo=segredo, redes=REDES)


def test_cliente_sem_servidor() -> None:
    config = gateway.ConfigGateway(api="http://127.0.0.1:9", segredo=SEGREDO, redes=REDES)
    with pytest.raises(gateway.GatewayIndisponivel):
        gateway.Gateway(config, tempo_limite=0.5).nomes()


# --- Limpeza periódica no ciclo da API ---------------------------------------------------------------------------


def test_limpeza_no_ciclo_da_api(capsys: pytest.CaptureFixture[str]) -> None:
    app = create_app(config_api.Configuracao(database_url=None, gateway=CONFIG))
    assert isinstance(app.state.gateway, gateway.Gateway)
    falso = GatewayFalso()
    t = uuid.uuid4()
    falso.caminhos = {gateway.nome_caminho(t, datetime.now(UTC) - timedelta(seconds=1)): ENDERECO, "live": ENDERECO}
    app.state.gateway = falso
    app.state.gateway_intervalo = 0.01
    with TestClient(app):
        for _ in range(200):
            if list(falso.caminhos) == ["live"] and falso.chamadas.count("nomes") >= 2:
                break
            time.sleep(0.01)
        falso.falhar = {"nomes"}
        for _ in range(200):
            if "gateway-indisponivel" in capsys.readouterr().out:
                break
            time.sleep(0.01)
        else:  # pragma: no cover - só se a limpeza não registrar a falha
            pytest.fail("a falha da limpeza não foi registrada")
    assert list(falso.caminhos) == ["live"]
    assert create_app(config_api.Configuracao(database_url=None)).state.gateway is None


# --- Rotas da fonte RTSP (PostgreSQL) ----------------------------------------------------------------------------


def _fonte(pessoa: Pessoa, dojo: str, transmissao: str) -> str:
    return f"{V1}/dojos/{dojo}/transmissoes/{transmissao}/fonte-rtsp"


def _por(pessoa: Pessoa, dojo: str, transmissao: str, endereco: str = ENDERECO) -> Any:
    return pessoa.client.put(_fonte(pessoa, dojo, transmissao), json={"endereco": endereco})


def _preparar(cen: Midia) -> tuple[Pessoa, str, str, GatewayFalso]:
    falso = ligar(cen.mundo.app)
    k, dojo = cen.a.kendoca, cen.a.id
    consentir(k, dojo)
    return k, dojo, _sessao(k, dojo, "luta"), falso


@pytest.mark.postgres
def test_por_trocar_renovar_e_tirar(cen: Midia, capsys: pytest.CaptureFixture[str]) -> None:
    k, dojo, sessao, falso = _preparar(cen)
    transmissao = abrir(k, dojo, sessao)
    agora = cen.mundo.relogio.agora

    r = _por(k, dojo, transmissao)
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert set(corpo) == {"whep_url", "token", "token_expira_em", "fonte_expira_em"}
    ((nome, endereco),) = falso.caminhos.items()
    assert endereco == ENDERECO and corpo["whep_url"] == f"http://127.0.0.1:8889/{nome}/whep"
    caminho = gateway.ler_caminho(nome)
    assert caminho is not None and str(caminho.transmissao_id) == transmissao
    assert caminho.expira == (agora + gateway.VALIDADE_CAMINHO).replace(microsecond=0)
    assert datetime.fromisoformat(corpo["token_expira_em"]) == agora + gateway.VALIDADE_TOKEN
    assinar = cen.mundo.app.state.config.identidade.chaves.assinar_gateway
    leitura = gateway.conferir_token(assinar, corpo["token"], agora)
    assert leitura is not None and leitura.caminho == nome and str(leitura.usuario_id) == str(k.id)
    assert SENHA_CELULAR not in r.text
    assert _acoes(cen.mundo, dojo).count("transmissao.fonte_rtsp") == 1

    # A senha do celular muda a cada transmissão: o mesmo caminho recebe o endereço novo.
    novo = ENDERECO.replace("192.168.50.10", "192.168.50.11")
    assert _por(k, dojo, transmissao, novo).status_code == 200
    assert falso.caminhos == {nome: novo}
    # Um caminho a mais da mesma transmissão (sobra de uma corrida) sai na troca; um vencido fica para a limpeza.
    sobra = gateway.nome_caminho(uuid.UUID(transmissao), agora + timedelta(hours=1))
    vencido = gateway.nome_caminho(uuid.UUID(transmissao), agora - timedelta(seconds=1))
    falso.caminhos |= {sobra: novo, vencido: novo}
    assert _por(k, dojo, transmissao).status_code == 200
    assert set(falso.caminhos) == {nome, vencido} or set(falso.caminhos) == {sobra, vencido}

    # O token renova; o prazo nunca passa do caminho (aqui, um caminho que vence em 5 minutos).
    perto = gateway.nome_caminho(uuid.UUID(transmissao), agora + timedelta(minutes=5))
    falso.caminhos = {perto: novo}
    r = k.post(f"/dojos/{dojo}/transmissoes/{transmissao}/fonte-rtsp/token")
    assert r.status_code == 200, r.text
    assert datetime.fromisoformat(r.json()["token_expira_em"]) == gateway.ler_caminho(perto).expira  # type: ignore[union-attr]
    assert gateway.conferir_token(assinar, r.json()["token"], agora) is not None

    # Tirar a fonte apaga os caminhos da transmissão; renovar sem caminho é `fonte-ausente`.
    assert k.delete(f"/dojos/{dojo}/transmissoes/{transmissao}/fonte-rtsp").status_code == 204
    assert falso.caminhos == {}
    assert _codigo(k.post(f"/dojos/{dojo}/transmissoes/{transmissao}/fonte-rtsp/token")) == "fonte-ausente"
    assert SENHA_CELULAR not in capsys.readouterr().out


@pytest.mark.postgres
def test_por_camera_sem_usuario_e_senha(cen: Midia) -> None:
    k, dojo, sessao, falso = _preparar(cen)
    camera = "rtsp://192.168.50.10:554/cam/realmonitor?channel=1&subtype=0"
    r = _por(k, dojo, abrir(k, dojo, sessao), camera)
    assert r.status_code == 200, r.text
    assert list(falso.caminhos.values()) == [camera] and "192.168.50.10" not in r.text


@pytest.mark.postgres
def test_recusas(cen: Midia) -> None:
    k, dojo, sessao, falso = _preparar(cen)
    transmissao = abrir(k, dojo, sessao)
    caminho = f"/dojos/{dojo}/transmissoes/{transmissao}/fonte-rtsp"

    r = _por(k, dojo, transmissao, ENDERECO.replace("192.168.50.10", "192.168.60.10"))
    assert _codigo(r) == "endereco-recusado" and SENHA_CELULAR not in r.text
    assert _codigo(_por(k, dojo, transmissao, "rtsp://so-usuario@192.168.50.10:8554/live")) == "endereco-recusado"
    r = k.client.put(V1 + caminho, json={"endereco": "x" * 513})
    assert _codigo(r) == "entrada-invalida" and "xxx" not in r.text
    assert _codigo(k.client.put(V1 + caminho, json={})) == "entrada-invalida"
    assert falso.caminhos == {}

    # Gateway fora do ar em cada passo: 503.
    agora, tid = cen.mundo.relogio.agora, uuid.UUID(transmissao)
    for operacao in ("nomes", "colocar"):
        falso.falhar = {operacao}
        assert _codigo(_por(k, dojo, transmissao)) == "gateway-indisponivel", operacao
    falso.falhar = {"nomes"}
    assert _codigo(k.post(caminho + "/token")) == "gateway-indisponivel"
    falso.falhar = {"apagar"}
    dois = {gateway.nome_caminho(tid, agora + timedelta(hours=h)): ENDERECO for h in (1, 2)}
    falso.caminhos = dict(dois)
    assert _codigo(_por(k, dojo, transmissao)) == "gateway-indisponivel"  # a sobra não sai
    assert _codigo(k.delete(caminho)) == "gateway-indisponivel"
    falso.falhar, falso.caminhos = set(), {}

    # Sem gateway configurado, as três rotas respondem 503.
    with _trocar(cen.mundo.app.state, "gateway", None):
        assert _codigo(_por(k, dojo, transmissao)) == "gateway-indisponivel"
        assert _codigo(k.post(caminho + "/token")) == "gateway-indisponivel"
        assert _codigo(k.delete(caminho)) == "gateway-indisponivel"

    # Acesso: só o titular, no próprio dojo.
    assert _codigo(_por(cen.kendoca2, dojo, transmissao)) == "sem-permissao"
    assert _codigo(_por(cen.a.professor, dojo, transmissao)) == "sem-permissao"
    assert _codigo(_por(cen.b.kendoca, dojo, transmissao)) == "nao-encontrado"
    assert _codigo(_por(k, dojo, str(uuid.uuid4()))) == "nao-encontrado"

    # Transmissão encerrada: 409, e nada no gateway.
    assert k.post(f"/dojos/{dojo}/transmissoes/{transmissao}/cancelar").status_code == 200
    assert _codigo(_por(k, dojo, transmissao)) == "transmissao-encerrada"
    assert _codigo(k.post(caminho + "/token")) == "transmissao-encerrada"
    assert _codigo(k.delete(caminho)) == "transmissao-encerrada"
    assert _acoes(cen.mundo, dojo).count("transmissao.fonte_rtsp") == 0


@pytest.mark.postgres
def test_fim_cancelamento_e_falha_tiram_a_fonte(cen: Midia, capsys: pytest.CaptureFixture[str]) -> None:
    k, dojo, sessao, falso = _preparar(cen)

    def com_fonte(transmissao: str) -> None:
        assert _por(k, dojo, transmissao).status_code == 200
        assert any(transmissao in nome for nome in falso.caminhos)

    def sem_fonte(transmissao: str) -> bool:
        return not any(transmissao in nome for nome in falso.caminhos)

    # Cancelar pela API HTTP.
    t1 = abrir(k, dojo, sessao)
    com_fonte(t1)
    assert k.post(f"/dojos/{dojo}/transmissoes/{t1}/cancelar").status_code == 200
    assert sem_fonte(t1)

    # Concluir pelo WebSocket.
    t2 = transmitir(cen, k, dojo, sessao, [quadro(0)])
    com_fonte(t2)
    with k.client.websocket_connect(_url(t2, dojo)) as conexao:
        conexao.receive_json()
        conexao.send_json({"tipo": "fim"})
        assert conexao.receive_json()["tipo"] == "concluida"
    assert sem_fonte(t2)

    # Cancelar pelo WebSocket.
    t3 = abrir(k, dojo, sessao)
    com_fonte(t3)
    with k.client.websocket_connect(_url(t3, dojo)) as conexao:
        conexao.receive_json()
        conexao.send_json({"tipo": "cancelar"})
        assert conexao.receive_json() == {"tipo": "cancelada"}
    assert sem_fonte(t3)

    # Quadro inválido: a transmissão falha e a fonte sai.
    t4 = abrir(k, dojo, sessao)
    com_fonte(t4)
    with k.client.websocket_connect(_url(t4, dojo)) as conexao:
        conexao.receive_json()
        conexao.send_json(lote(0, [quadro(0) | {"keypoints": "x"}], 0))
        assert conexao.receive_json()["tipo"] == "erro"
        assert _fechado(conexao) == rotas.ENCERRADA
    assert sem_fonte(t4)

    # Abandonada por inatividade: a próxima conexão encerra e tira a fonte. Com o gateway fora do ar, só o log.
    for transmissao, falhar in ((abrir(k, dojo, sessao), set()), (abrir(k, dojo, sessao), {"nomes"})):
        com_fonte(transmissao)
        cen.mundo.sql(
            "UPDATE app.transmissao SET atualizada_em = now() - interval '11 minutes' WHERE id = :i", i=transmissao
        )
        falso.falhar = falhar
        with k.client.websocket_connect(_url(transmissao, dojo)) as conexao:
            assert conexao.receive_json() == {"tipo": "erro", "codigo": "transmissao-encerrada"}
            assert _fechado(conexao) == rotas.ENCERRADA
        assert sem_fonte(transmissao) is not bool(falhar)
        falso.falhar = set()
    assert '"evento": "gateway-indisponivel", "acao": "soltar"' in capsys.readouterr().out

    # Sem gateway, o fim não tenta nada.
    with _trocar(cen.mundo.app.state, "gateway", None):
        t5 = abrir(k, dojo, sessao)
        assert k.post(f"/dojos/{dojo}/transmissoes/{t5}/cancelar").status_code == 200


# --- Gancho de autorização (PostgreSQL) --------------------------------------------------------------------------


def _gancho(cliente: TestClient, chave: str = SEGREDO, **corpo: str) -> int:
    r = cliente.post(f"{V1}/interno/gateway/autorizar?chave={chave}", json=corpo)
    assert r.content == b""
    return r.status_code


@pytest.mark.postgres
def test_gancho(cen: Midia) -> None:
    k, dojo, sessao, _ = _preparar(cen)
    app, cliente = cen.mundo.app, TestClient(cen.mundo.app, base_url="https://testserver")
    transmissao = abrir(k, dojo, sessao)
    corpo = _por(k, dojo, transmissao).json()
    nome = corpo["whep_url"].split("/")[-2]
    leitura = {"action": "read", "protocol": "webrtc", "path": nome, "token": corpo["token"]}

    assert _gancho(cliente, **leitura) == 200
    # O gancho fica fora do OpenAPI.
    assert not [p for p in app.openapi()["paths"] if "/interno/" in p]

    # Segredo e API de controle.
    assert _gancho(cliente, chave="errada", **leitura) == 401
    assert _gancho(cliente, chave="", **leitura) == 401
    assert _gancho(cliente, action="api", user="senpai", password=SEGREDO) == 200
    assert _gancho(cliente, action="api", user="senpai", password="outra") == 401
    assert _gancho(cliente, action="api", user="admin", password=SEGREDO) == 401

    # Só ler, só por WebRTC, só aquele caminho, só com o token.
    assert _gancho(cliente, **(leitura | {"action": "publish"})) == 401
    assert _gancho(cliente, **(leitura | {"action": "playback"})) == 401
    assert _gancho(cliente, **(leitura | {"protocol": "rtsp"})) == 401
    assert _gancho(cliente, **(leitura | {"path": "live"})) == 401
    assert _gancho(cliente, **(leitura | {"token": ""})) == 401
    assert _gancho(cliente, **(leitura | {"token": corpo["token"] + "x"})) == 401

    # Tokens assinados por nós, mas que não batem com o caminho, a transmissão, o titular ou o dojo.
    assinar = app.state.config.identidade.chaves.assinar_gateway
    agora = cen.mundo.relogio.agora
    tid, did, uid = uuid.UUID(transmissao), uuid.UUID(dojo), uuid.UUID(str(k.id))

    def token(**troca: Any) -> dict[str, str]:
        dados = {
            "transmissao_id": tid,
            "dojo_id": did,
            "usuario_id": uid,
            "caminho": nome,
            "expira": agora + timedelta(minutes=5),
        } | troca
        return leitura | {"path": dados["caminho"], "token": gateway.emitir_token(assinar, gateway.Leitura(**dados))}

    outro = gateway.nome_caminho(uuid.uuid4(), agora + timedelta(hours=1))
    assert _gancho(cliente, **token(caminho=outro)) == 401  # caminho de outra transmissão
    assert _gancho(cliente, **token(caminho="live")) == 401  # nome fora do formato
    passado = gateway.nome_caminho(tid, agora - timedelta(seconds=1))
    assert _gancho(cliente, **token(caminho=passado)) == 401  # caminho vencido
    assert _gancho(cliente, **token(usuario_id=uuid.UUID(str(cen.kendoca2.id)))) == 401  # não é o titular
    assert _gancho(cliente, **token(usuario_id=uuid.uuid4())) == 401  # usuário que não existe
    assert _gancho(cliente, **token(dojo_id=uuid.UUID(cen.b.id))) == 401  # sem vínculo nesse dojo
    assert _gancho(cliente, **token(transmissao_id=uuid.uuid4(), caminho=nome)) == 401  # outro ID no token

    # O token vence em 15 min.
    cen.mundo.relogio.agora = agora + gateway.VALIDADE_TOKEN
    assert _gancho(cliente, **leitura) == 401
    cen.mundo.relogio.agora = agora

    # Transmissão parada há mais de 10 min, conta suspensa, vínculo encerrado e transmissão encerrada.
    cen.mundo.sql("UPDATE app.transmissao SET atualizada_em = now() - interval '11 minutes' WHERE id = :i", i=tid)
    cen.mundo.relogio.agora = datetime.now(UTC)
    assert _gancho(cliente, **token(expira=cen.mundo.relogio.agora + timedelta(minutes=5))) == 401
    cen.mundo.relogio.agora = agora
    cen.mundo.sql("UPDATE app.transmissao SET atualizada_em = :a WHERE id = :i", a=agora, i=tid)
    assert _gancho(cliente, **leitura) == 200
    cen.mundo.sql("UPDATE app.usuario SET situacao = 'suspensa' WHERE id = :u", u=uid)
    assert _gancho(cliente, **leitura) == 401
    cen.mundo.sql("UPDATE app.usuario SET situacao = 'ativa' WHERE id = :u", u=uid)
    cen.mundo.sql(
        "UPDATE app.vinculo_dojo SET situacao = 'encerrado' WHERE usuario_id = :u AND dojo_id = :d", u=uid, d=did
    )
    assert _gancho(cliente, **leitura) == 401
    cen.mundo.sql("UPDATE app.vinculo_dojo SET situacao = 'ativo' WHERE usuario_id = :u AND dojo_id = :d", u=uid, d=did)
    assert _gancho(cliente, **leitura) == 200
    cen.mundo.sql("UPDATE app.transmissao SET situacao = 'cancelada', encerrada_em = now() WHERE id = :i", i=tid)
    assert _gancho(cliente, **leitura) == 401

    # Sem banco, sem identidade ou sem gateway configurado: sempre 401.
    cen.mundo.sql("UPDATE app.transmissao SET situacao = 'aberta', encerrada_em = NULL WHERE id = :i", i=tid)
    with _trocar(app.state, "sessoes", None):
        assert _gancho(cliente, **leitura) == 401
    config = app.state.config
    with _trocar(app.state, "config", config.__class__(**{**config.__dict__, "identidade": None})):
        assert _gancho(cliente, **leitura) == 401
    with _trocar(app.state, "config", config.__class__(**{**config.__dict__, "gateway": None})):
        assert _gancho(cliente, action="api", user="senpai", password=SEGREDO) == 401
