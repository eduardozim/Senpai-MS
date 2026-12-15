"""Formato cifrado dos objetos (F06-05, #112; vídeos e keypoints cifrados na aplicação).

Cada objeto tem uma chave AES-256-GCM própria e aleatória. Ela vai no cabeçalho, embrulhada pela chave derivada
da mestra (`Chaves.embrulhar`), com o ID do objeto como dado associado: um arquivo copiado para o lugar de outro
objeto não decifra. O conteúdo vai em blocos de 64 KiB, cada um cifrado à parte; ler um trecho (`Range`) decifra
só os blocos que ele toca.

Layout:

- cabeçalho: `SNPO`, versão (1 byte), tamanho do bloco (u32), tamanho da chave embrulhada (u16), chave embrulhada;
- blocos: AES-GCM com nonce igual ao índice do bloco (a chave é única por objeto) e, como dado associado, o SHA-256
  do cabeçalho, o índice (u64) e a marca de último bloco (1 byte).

Os blocos têm todos o tamanho cheio, menos o último, que pode ser vazio e leva a marca de final. Um arquivo
cortado, com blocos trocados ou com o cabeçalho alterado não decifra (`ObjetoCorrompido`).
"""

from __future__ import annotations

import hashlib
import struct
from collections.abc import Iterator
from typing import BinaryIO, Protocol

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGICA = b"SNPO"
VERSAO = 1
BLOCO = 64 * 1024
TAG = 16
_CABECALHO = struct.Struct(">BIH")
_INDICE = struct.Struct(">Q?")


class ObjetoCorrompido(Exception):
    """O arquivo não decifra: cortado, alterado, de outro objeto ou de outra chave mestra."""


class Embrulho(Protocol):
    def embrulhar(self, chave_objeto: bytes, contexto: bytes) -> bytes: ...

    def desembrulhar(self, blob: bytes, contexto: bytes) -> bytes: ...


def _nonce(indice: int) -> bytes:
    return indice.to_bytes(12, "big")


def _associado(resumo_cabecalho: bytes, indice: int, final: bool) -> bytes:
    return resumo_cabecalho + _INDICE.pack(indice, final)


class Cifrador:
    """Cifra o conteúdo em `destino`, bloco a bloco. Guarda o SHA-256 e o tamanho do conteúdo em claro."""

    def __init__(self, destino: BinaryIO, embrulho: Embrulho, contexto: bytes, bloco: int = BLOCO) -> None:
        chave = AESGCM.generate_key(bit_length=256)
        embrulhada = embrulho.embrulhar(chave, contexto)
        cabecalho = MAGICA + _CABECALHO.pack(VERSAO, bloco, len(embrulhada)) + embrulhada
        destino.write(cabecalho)
        self._aes = AESGCM(chave)
        self._resumo = hashlib.sha256(cabecalho).digest()
        self._destino = destino
        self._bloco = bloco
        self._pendente = bytearray()
        self._indice = 0
        self._sha = hashlib.sha256()
        self._finalizado = False
        self.tamanho = 0

    @property
    def sha256(self) -> str:
        return self._sha.hexdigest()

    def _gravar(self, dados: bytes, final: bool) -> None:
        associado = _associado(self._resumo, self._indice, final)
        self._destino.write(self._aes.encrypt(_nonce(self._indice), dados, associado))
        self._indice += 1

    def escrever(self, dados: bytes) -> None:
        if self._finalizado:
            raise ValueError("objeto já finalizado")
        self.tamanho += len(dados)
        self._sha.update(dados)
        self._pendente += dados
        while len(self._pendente) >= self._bloco:
            self._gravar(bytes(self._pendente[: self._bloco]), final=False)
            del self._pendente[: self._bloco]

    def finalizar(self) -> None:
        if not self._finalizado:
            self._gravar(bytes(self._pendente), final=True)
            self._pendente.clear()
            self._finalizado = True


class Decifrador:
    """Lê um objeto cifrado aberto em `origem`, de `tamanho_arquivo` bytes."""

    def __init__(self, origem: BinaryIO, tamanho_arquivo: int, embrulho: Embrulho, contexto: bytes) -> None:
        fixo = len(MAGICA) + _CABECALHO.size
        inicio = origem.read(fixo)
        if len(inicio) != fixo or inicio[: len(MAGICA)] != MAGICA:
            raise ObjetoCorrompido("cabeçalho")
        versao, bloco, tamanho_chave = _CABECALHO.unpack(inicio[len(MAGICA) :])
        if versao != VERSAO or bloco <= 0:
            raise ObjetoCorrompido("versão")
        embrulhada = origem.read(tamanho_chave)
        if len(embrulhada) != tamanho_chave:
            raise ObjetoCorrompido("cabeçalho")
        try:
            chave = embrulho.desembrulhar(embrulhada, contexto)
        except (InvalidTag, ValueError):
            raise ObjetoCorrompido("chave") from None
        self._cabecalho = fixo + tamanho_chave
        corpo = tamanho_arquivo - self._cabecalho
        cheio = bloco + TAG
        self._blocos = max(-(-corpo // cheio), 1)
        ultimo = corpo - (self._blocos - 1) * cheio
        if not TAG <= ultimo < cheio:
            raise ObjetoCorrompido("tamanho")
        self._aes = AESGCM(chave)
        self._resumo = hashlib.sha256(inicio + embrulhada).digest()
        self._origem = origem
        self._bloco = bloco
        self.tamanho = corpo - TAG * self._blocos

    def _bloco_claro(self, indice: int) -> bytes:
        cheio = self._bloco + TAG
        self._origem.seek(self._cabecalho + indice * cheio)
        cifrado = self._origem.read(cheio)
        final = indice == self._blocos - 1
        try:
            return self._aes.decrypt(_nonce(indice), cifrado, _associado(self._resumo, indice, final))
        except InvalidTag:
            raise ObjetoCorrompido("bloco") from None

    def trechos(self, inicio: int = 0, fim: int | None = None) -> Iterator[bytes]:
        """O conteúdo de `inicio` até `fim` (exclusivo; padrão: o fim do objeto), em trechos de até um bloco."""
        fim = self.tamanho if fim is None else min(fim, self.tamanho)
        if inicio >= fim:
            if self.tamanho == 0:
                self._bloco_claro(0)  # confere a marca de final do objeto vazio
            return
        for indice in range(inicio // self._bloco, (fim - 1) // self._bloco + 1):
            claro = self._bloco_claro(indice)
            base = indice * self._bloco
            yield claro[max(inicio - base, 0) : fim - base]
