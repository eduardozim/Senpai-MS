"""Chaves derivadas da `SENPAI_CHAVE_SEGREDOS` (decisão P8; F06-03, #108).

Uma chave mestra de 32 bytes, em base64. Por HKDF-SHA256 saem:
- a chave AES-256-GCM do segredo do MFA; o ID do usuário entra como dado associado, e um segredo copiado para outra
  conta não decifra;
- a chave HMAC-SHA256 dos IPs e dos códigos de recuperação;
- a chave AES-256-GCM que embrulha a chave de cada objeto do armazenamento (F06-05, #112; R6); o ID do objeto entra
  como dado associado;
- a chave HMAC-SHA256 das URLs temporárias do armazenamento (R5);
- a chave HMAC-SHA256 do token de leitura do gateway RTSP (F08-08b, #233; B5);
- a chave AES-256-GCM dos cookies da conta de download do laboratório (F09 entrega 2, #299; LJ2).

Perder a chave mestra torna ilegíveis os segredos de MFA e os vídeos e keypoints guardados: guarde-a com o backup do banco (docs/SETUP.md, seção 14).
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import os

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from senpai_backend.identidade.erros import ConfigIdentidadeError

CHAVE_ENV = "SENPAI_CHAVE_SEGREDOS"
TAMANHO = 32
_NONCE = 12


def _derivar(mestra: bytes, finalidade: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=TAMANHO, salt=None, info=finalidade).derive(mestra)


class Chaves:
    def __init__(self, mestra: bytes) -> None:
        if len(mestra) != TAMANHO:
            raise ConfigIdentidadeError(f"{CHAVE_ENV} precisa ter {TAMANHO} bytes")
        self._aes = AESGCM(_derivar(mestra, b"senpai/mfa/v1"))
        self._hmac = _derivar(mestra, b"senpai/hmac/v1")
        self._objetos = AESGCM(_derivar(mestra, b"senpai/objetos/v1"))
        self._urls = _derivar(mestra, b"senpai/objetos-url/v1")
        self._gateway = _derivar(mestra, b"senpai/gateway-token/v1")
        self._conta = AESGCM(_derivar(mestra, b"senpai/lab-conta/v1"))

    @classmethod
    def de_base64(cls, texto: str) -> Chaves:
        try:
            mestra = base64.b64decode(texto.strip(), validate=True)
        except (binascii.Error, ValueError):
            raise ConfigIdentidadeError(f"{CHAVE_ENV} não é base64 válido") from None
        return cls(mestra)

    def cifrar(self, dado: bytes, contexto: bytes) -> bytes:
        nonce = os.urandom(_NONCE)
        return nonce + self._aes.encrypt(nonce, dado, contexto)

    def decifrar(self, blob: bytes, contexto: bytes) -> bytes:
        return self._aes.decrypt(blob[:_NONCE], blob[_NONCE:], contexto)

    def cifrar_conta(self, dado: bytes, contexto: bytes) -> bytes:
        nonce = os.urandom(_NONCE)
        return nonce + self._conta.encrypt(nonce, dado, contexto)

    def decifrar_conta(self, blob: bytes, contexto: bytes) -> bytes:
        return self._conta.decrypt(blob[:_NONCE], blob[_NONCE:], contexto)

    def hmac(self, valor: str) -> str:
        return hmac.new(self._hmac, valor.encode("utf-8"), hashlib.sha256).hexdigest()

    def embrulhar(self, chave_objeto: bytes, contexto: bytes) -> bytes:
        """Cifra a chave de um objeto do armazenamento; `contexto` identifica o objeto."""
        nonce = os.urandom(_NONCE)
        return nonce + self._objetos.encrypt(nonce, chave_objeto, contexto)

    def desembrulhar(self, blob: bytes, contexto: bytes) -> bytes:
        return self._objetos.decrypt(blob[:_NONCE], blob[_NONCE:], contexto)

    def assinar_url(self, dados: bytes) -> bytes:
        return hmac.new(self._urls, dados, hashlib.sha256).digest()

    def assinar_gateway(self, dados: bytes) -> bytes:
        return hmac.new(self._gateway, dados, hashlib.sha256).digest()
