"""URLs temporárias do armazenamento, assinadas com HMAC-SHA256 (F06-05, #112; decisão R5).

O token leva a operação (`enviar` ou `ler`), a chave e o contexto do objeto, a validade e o tipo de mídia; no
envio, também o tamanho e o SHA-256 declarados. Ele vale sem cookie, como uma URL pré-assinada do S3: quem a tem
envia ou lê aquele objeto, só até a validade. Por isso a validade é curta (15 minutos no envio, 5 na leitura) e
o token nunca vai para o log, que registra o modelo da rota (`/api/v1/objetos/{token}`).

Formato: `base64url(JSON)` + `.` + `base64url(HMAC)`. A chave do HMAC sai da `SENPAI_CHAVE_SEGREDOS` por HKDF.
"""

from __future__ import annotations

import base64
import binascii
import hmac
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Literal, Protocol

TAMANHO_MAXIMO = 2048
Operacao = Literal["enviar", "ler"]


class UrlInvalida(Exception):
    """Token adulterado, vencido, malformado ou de outra operação."""


class Assinador(Protocol):
    def assinar_url(self, dados: bytes) -> bytes: ...


@dataclass(frozen=True)
class Permissao:
    operacao: Operacao
    chave: str
    contexto: str
    expira: int  # segundos desde 1970, UTC
    tipo_midia: str
    tamanho: int | None = None
    sha256: str | None = None


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode("ascii")


def _de_b64(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


class Urls:
    def __init__(self, assinador: Assinador) -> None:
        self._assinador = assinador

    def emitir(self, permissao: Permissao) -> str:
        dados = json.dumps(asdict(permissao), separators=(",", ":"), sort_keys=True).encode("utf-8")
        return f"{_b64(dados)}.{_b64(self._assinador.assinar_url(dados))}"

    def conferir(self, token: str, operacao: Operacao, agora: datetime) -> Permissao:
        if len(token) > TAMANHO_MAXIMO or token.count(".") != 1:
            raise UrlInvalida
        corpo, assinatura = token.split(".")
        try:
            dados = _de_b64(corpo)
            recebida = _de_b64(assinatura)
        except (binascii.Error, ValueError):
            raise UrlInvalida from None
        if not hmac.compare_digest(recebida, self._assinador.assinar_url(dados)):
            raise UrlInvalida
        try:
            permissao = Permissao(**json.loads(dados))
        except (ValueError, TypeError):
            raise UrlInvalida from None
        if permissao.operacao != operacao or permissao.expira <= agora.timestamp():
            raise UrlInvalida
        return permissao
