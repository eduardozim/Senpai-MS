"""Fonte RTSP pelo gateway MediaMTX (F08-08b, #233; ADR 0016, decisões G1 a G10 e B1 a B12).

O celular (app SenpAI Mobile) ou uma câmera IP serve RTSP na rede local. O gateway puxa esse vídeo e só o repassa ao
navegador por WebRTC (WHEP); a pose continua no navegador (decisão 4 do ADR 0006). Este módulo não tem banco:

- **Configuração** (B4 e B9): `SENPAI_GATEWAY_API` (a API de controle, como `http://gateway:9997`),
  `SENPAI_GATEWAY_SEGREDO` (o segredo compartilhado com o gateway, gerado a cada partida pelo `ligar.sh`),
  `SENPAI_GATEWAY_REDES` (as redes de onde o endereço pode vir, separadas por vírgula) e `SENPAI_GATEWAY_WHEP_URL`
  (padrão `http://127.0.0.1:8889`). As três primeiras vêm juntas ou nenhuma; sem elas, o recurso fica desligado.
  Valores inválidos impedem a API de subir; a mensagem cita a variável, não o valor.
- **Endereço** (G4 e B4, revistas na F08-08e, #244): `rtsp://usuario:senha@IP:porta/caminho?parametros`, com IPv4
  dentro das redes configuradas. Usuário e senha vêm os dois ou nenhum: há câmera IP que não tem. O endereço e a senha
  nunca vão para o banco, os logs ou as respostas: só para o caminho do gateway.
- **Caminho** (B2): `t-<transmissão>-<expiração em segundos>`. A expiração (2 h) vai no nome, e a limpeza (B8) apaga os
  vencidos sem consultar o banco.
- **Token de leitura** (G5 e B5): assinado com HMAC-SHA256 (`Chaves.assinar_gateway`), válido por 15 minutos, com a
  transmissão, o dojo, o usuário e o caminho. Nada é guardado; o gancho confere o estado da transmissão a cada pedido.
- **API de controle** (B7): `urllib`, com Basic (`senpai` e o segredo), 3 s de tempo limite e sem proxy. Qualquer falha
  vira `GatewayIndisponivel`.
"""

from __future__ import annotations

import base64
import binascii
import hmac
import ipaddress
import json
import re
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

API_ENV = "SENPAI_GATEWAY_API"
SEGREDO_ENV = "SENPAI_GATEWAY_SEGREDO"
REDES_ENV = "SENPAI_GATEWAY_REDES"
WHEP_ENV = "SENPAI_GATEWAY_WHEP_URL"
WHEP_PADRAO = "http://127.0.0.1:8889"
SEGREDO_MINIMO = 32
USUARIO_SERVICO = "senpai"

VALIDADE_CAMINHO = timedelta(hours=2)
VALIDADE_TOKEN = timedelta(minutes=15)
TEMPO_LIMITE_S = 3.0
POR_PAGINA = 100

ENDERECO_MAXIMO = 512
CREDENCIAL_MAXIMA = 128
CAMINHO_MAXIMO = 200
PORTA_RTSP = 554
PORTA_MINIMA = 1024

# Caracteres que dispensam codificação na parte do usuário e da senha (RFC 3986), e a codificação `%XX`.
_CREDENCIAL = re.compile(r"(?:[A-Za-z0-9._~!$&'()*+,;=-]|%[0-9A-Fa-f]{2})+")
_CAMINHO_RTSP = re.compile(r"(?:/[A-Za-z0-9._~-]*)*")
_PARAMETROS = re.compile(r"[A-Za-z0-9._~=&-]+")
_NOME = re.compile(r"t-([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})-([0-9]{1,12})")
# Redes que nunca valem, mesmo dentro de uma rede privada declarada.
_PROIBIDAS = (
    ipaddress.IPv4Network("0.0.0.0/8"),
    ipaddress.IPv4Network("127.0.0.0/8"),
    ipaddress.IPv4Network("169.254.0.0/16"),
)


class ConfigGatewayError(ValueError):
    pass


class EnderecoRecusado(Exception):
    """O endereço não serve. A mensagem nunca leva o endereço."""


class GatewayIndisponivel(Exception):
    """A API de controle não respondeu, recusou a credencial ou devolveu um erro."""


@dataclass(frozen=True)
class ConfigGateway:
    api: str
    segredo: str = field(repr=False)  # nunca aparece numa exceção ou num log
    redes: tuple[ipaddress.IPv4Network, ...]
    whep: str = WHEP_PADRAO


def _url_http(texto: str, nome: str) -> str:
    partes = urlsplit(texto)
    if (
        partes.scheme not in ("http", "https")
        or not partes.hostname
        or partes.username is not None
        or partes.query
        or partes.fragment
        or partes.path not in ("", "/")
    ):
        raise ConfigGatewayError(f"{nome} precisa ser um endereço http(s) sem caminho, usuário, query ou fragmento")
    return texto.rstrip("/")


def _redes(texto: str) -> tuple[ipaddress.IPv4Network, ...]:
    redes = []
    for item in (parte.strip() for parte in texto.split(",")):
        if not item:
            continue
        try:
            rede = ipaddress.IPv4Network(item, strict=True)
        except ValueError:
            raise ConfigGatewayError(f"{REDES_ENV} precisa ser uma lista de redes IPv4, como 192.168.1.0/24") from None
        if not rede.is_private or rede.prefixlen < 8 or any(rede.overlaps(p) for p in _PROIBIDAS):
            raise ConfigGatewayError(f"{REDES_ENV} só aceita redes privadas, fora de loopback e de link-local")
        redes.append(rede)
    if not redes:
        raise ConfigGatewayError(f"{REDES_ENV} precisa de ao menos uma rede")
    return tuple(redes)


def carregar(source: Mapping[str, str]) -> ConfigGateway | None:
    api = source.get(API_ENV, "").strip()
    segredo = source.get(SEGREDO_ENV, "").strip()
    redes = source.get(REDES_ENV, "").strip()
    if not (api or segredo or redes):
        return None
    if not (api and segredo and redes):
        raise ConfigGatewayError(f"{API_ENV}, {SEGREDO_ENV} e {REDES_ENV} precisam vir juntas")
    if len(segredo) < SEGREDO_MINIMO or not segredo.isascii() or not segredo.isprintable() or ":" in segredo:
        raise ConfigGatewayError(f"{SEGREDO_ENV} precisa ter ao menos {SEGREDO_MINIMO} caracteres ASCII, sem ':'")
    whep = source.get(WHEP_ENV, "").strip() or WHEP_PADRAO
    return ConfigGateway(
        api=_url_http(api, API_ENV), segredo=segredo, redes=_redes(redes), whep=_url_http(whep, WHEP_ENV)
    )


# --- Endereço do celular ------------------------------------------------------------------------------------------


def validar_endereco(texto: str, redes: Iterable[ipaddress.IPv4Network]) -> str:
    """O endereço normalizado, ou `EnderecoRecusado` (sem dizer o motivo, que repetiria partes do endereço)."""
    if len(texto) > ENDERECO_MAXIMO or not texto.isascii() or not texto.isprintable() or " " in texto:
        raise EnderecoRecusado
    try:
        partes = urlsplit(texto)
        porta = partes.port
    except ValueError:
        raise EnderecoRecusado from None
    if partes.scheme != "rtsp" or "#" in texto:
        raise EnderecoRecusado
    # Sem `@`, a fonte não pede usuário e senha; com `@`, os dois são obrigatórios.
    acesso, arroba, hospedeiro = partes.netloc.rpartition("@")
    if arroba:
        usuario, _, senha = acesso.partition(":")
        for credencial in (usuario, senha):
            if len(credencial) > CREDENCIAL_MAXIMA or _CREDENCIAL.fullmatch(credencial) is None:
                raise EnderecoRecusado
    host = hospedeiro if porta is None else hospedeiro.rsplit(":", 1)[0]
    try:
        ip = ipaddress.IPv4Address(host)
    except ValueError:
        raise EnderecoRecusado from None
    if not any(ip in rede for rede in redes) or any(ip in p for p in _PROIBIDAS):
        raise EnderecoRecusado
    porta = PORTA_RTSP if porta is None else porta
    if porta != PORTA_RTSP and not PORTA_MINIMA <= porta <= 65535:
        raise EnderecoRecusado
    caminho = partes.path
    if _CAMINHO_RTSP.fullmatch(caminho) is None:
        raise EnderecoRecusado
    if "?" in texto:
        if _PARAMETROS.fullmatch(partes.query) is None:
            raise EnderecoRecusado
        caminho = f"{caminho}?{partes.query}"
    if len(caminho) > CAMINHO_MAXIMO:
        raise EnderecoRecusado
    return f"rtsp://{acesso}{arroba}{ip}:{porta}{caminho}"


# --- Caminho e token ----------------------------------------------------------------------------------------------


def nome_caminho(transmissao_id: uuid.UUID, expira: datetime) -> str:
    return f"t-{transmissao_id}-{int(expira.timestamp())}"


@dataclass(frozen=True)
class Caminho:
    nome: str
    transmissao_id: uuid.UUID
    expira: datetime


def ler_caminho(nome: str) -> Caminho | None:
    achado = _NOME.fullmatch(nome)
    if achado is None:
        return None
    return Caminho(nome, uuid.UUID(achado.group(1)), datetime.fromtimestamp(int(achado.group(2)), UTC))


@dataclass(frozen=True)
class Leitura:
    """O que o token de leitura autoriza: ler o `caminho` da transmissão, em nome do usuário, até `expira`."""

    transmissao_id: uuid.UUID
    dojo_id: uuid.UUID
    usuario_id: uuid.UUID
    caminho: str
    expira: datetime


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode("ascii")


def _de_b64(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def emitir_token(assinar: Callable[[bytes], bytes], leitura: Leitura) -> str:
    corpo = json.dumps(
        {
            "v": 1,
            "t": str(leitura.transmissao_id),
            "d": str(leitura.dojo_id),
            "u": str(leitura.usuario_id),
            "c": leitura.caminho,
            "e": int(leitura.expira.timestamp()),
        },
        separators=(",", ":"),
    ).encode()
    return f"{_b64(corpo)}.{_b64(assinar(corpo))}"


def conferir_token(assinar: Callable[[bytes], bytes], token: str, agora: datetime) -> Leitura | None:
    """A leitura que o token autoriza, ou `None` se ele estiver mal formado, com outra assinatura ou vencido."""
    corpo_b64, ponto, assinatura_b64 = token.partition(".")
    if not ponto or not token.isascii():
        return None
    try:
        corpo, assinatura = _de_b64(corpo_b64), _de_b64(assinatura_b64)
    except (binascii.Error, ValueError):
        return None
    if not hmac.compare_digest(assinar(corpo), assinatura):
        return None
    try:
        dados = json.loads(corpo)
        leitura = Leitura(
            transmissao_id=uuid.UUID(dados["t"]),
            dojo_id=uuid.UUID(dados["d"]),
            usuario_id=uuid.UUID(dados["u"]),
            caminho=str(dados["c"]),
            expira=datetime.fromtimestamp(int(dados["e"]), UTC),
        )
    except (ValueError, KeyError, TypeError):  # pragma: no cover - só um corpo assinado por nós chega aqui
        return None
    return leitura if dados.get("v") == 1 and leitura.expira > agora else None


# --- API de controle do MediaMTX -------------------------------------------------------------------------------------


class Gateway:
    """Cliente da API de controle (`/v3/config/paths/...`). Só fala com o endereço da configuração."""

    def __init__(self, config: ConfigGateway, tempo_limite: float = TEMPO_LIMITE_S) -> None:
        self._base = config.api
        credencial = base64.b64encode(f"{USUARIO_SERVICO}:{config.segredo}".encode()).decode("ascii")
        self._cabecalhos = {"Authorization": f"Basic {credencial}"}
        self._tempo = tempo_limite
        # Sem proxy: o gateway está na rede do Compose, e um proxy do ambiente veria a credencial.
        self._abrir = urllib.request.build_opener(urllib.request.ProxyHandler({})).open

    def _pedir(self, metodo: str, caminho: str, corpo: dict[str, Any] | None = None) -> tuple[int, Any]:
        dados = None if corpo is None else json.dumps(corpo).encode()
        cabecalhos = dict(self._cabecalhos)
        if dados is not None:
            cabecalhos["Content-Type"] = "application/json"
        pedido = urllib.request.Request(self._base + caminho, data=dados, method=metodo, headers=cabecalhos)
        try:
            with self._abrir(pedido, timeout=self._tempo) as resposta:
                texto = resposta.read()
                return resposta.status, json.loads(texto) if texto else None
        except urllib.error.HTTPError as erro:
            erro.close()
            return erro.code, None
        except (OSError, ValueError):
            raise GatewayIndisponivel from None

    def colocar(self, nome: str, endereco: str) -> None:
        """Cria o caminho, ou troca a fonte de um que já existe (a senha do celular muda a cada transmissão)."""
        conf = {"source": endereco, "sourceOnDemand": True, "rtspTransport": "tcp", "maxReaders": 2}
        status, _ = self._pedir("POST", f"/v3/config/paths/replace/{nome}", conf)
        if status == 404:
            status, _ = self._pedir("POST", f"/v3/config/paths/add/{nome}", conf)
        if status != 200:
            raise GatewayIndisponivel

    def apagar(self, nome: str) -> None:
        status, _ = self._pedir("DELETE", f"/v3/config/paths/delete/{nome}")
        if status not in (200, 404):
            raise GatewayIndisponivel

    def nomes(self) -> list[str]:
        """Os nomes de todos os caminhos configurados, página por página."""
        nomes: list[str] = []
        pagina = 0
        while True:
            status, corpo = self._pedir("GET", f"/v3/config/paths/list?page={pagina}&itemsPerPage={POR_PAGINA}")
            if status != 200 or not isinstance(corpo, dict):
                raise GatewayIndisponivel
            nomes.extend(str(item.get("name", "")) for item in corpo.get("items") or [] if isinstance(item, dict))
            pagina += 1
            if pagina >= int(corpo.get("pageCount") or 0):
                return nomes


def caminhos_da(gateway: Gateway, transmissao_id: uuid.UUID) -> list[Caminho]:
    return [c for c in map(ler_caminho, gateway.nomes()) if c is not None and c.transmissao_id == transmissao_id]


def soltar(gateway: Gateway, transmissao_id: uuid.UUID) -> None:
    """Apaga os caminhos da transmissão (fim, cancelamento, falha ou pedido do titular)."""
    for caminho in caminhos_da(gateway, transmissao_id):
        gateway.apagar(caminho.nome)


def limpar(gateway: Gateway, agora: datetime) -> int:
    """Apaga os caminhos vencidos (B8) e devolve quantos. Caminhos de outro formato não são tocados."""
    vencidos = [c for c in map(ler_caminho, gateway.nomes()) if c is not None and c.expira <= agora]
    for caminho in vencidos:
        gateway.apagar(caminho.nome)
    return len(vencidos)
