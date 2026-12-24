"""Recebimento dos keypoints `pose.v1` em NDJSON (F06-05, #112; decisão R7).

Um quadro `pose.v1` por linha, com ou sem gzip. Tudo é conferido enquanto chega, sem guardar o corpo inteiro na
memória:

- cada quadro, contra o JSON Schema `pose.v1` de `packages/schemas`;
- um só `source_id`, um só modelo e um só tamanho de imagem em todos os quadros;
- `frame_index` crescente e `timestamp_ms` que não volta;
- pesos do modelo na lista aprovada (`SENPAI_POSE_PESOS_SHA256`);
- se o envio aponta um vídeo, o tamanho da imagem igual ao declarado para ele.

A transmissão ao vivo (F08-06a, #223; L4) usa o mesmo validador, quadro a quadro: `estado()` e `retomar()` guardam e
devolvem o que ele precisa lembrar entre os lotes (o primeiro quadro e o anterior, sem os keypoints).

O armazenamento recebe o NDJSON comprimido (o gzip enviado, ou um gzip feito aqui). O SHA-256 guardado é o do
NDJSON sem compressão. Nenhuma regra de Kendo roda aqui (F06-06).
"""

from __future__ import annotations

import hashlib
import json
import math
import zlib
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from functools import cache
from typing import Any

from jsonschema import Draft202012Validator
from senpai_schemas import POSE_V1, load_schema

from senpai_backend.midia.erros import ErroMidia

LINHA_MAXIMA = 1024 * 1024
DESCOMPRIMIDO_MAXIMO = 1024 * 1024 * 1024
_SAIDA = 1024 * 1024
_GZIP = 31  # wbits do zlib para o formato gzip


@cache
def _validador() -> Draft202012Validator:
    return Draft202012Validator(load_schema(POSE_V1))


def _recusar_constante(_nome: str) -> float:
    raise ValueError("NaN e Infinity não são JSON")


@dataclass(frozen=True)
class Recebido:
    sha256: str
    quadros: int
    modelo_sha256: str


class ValidadorPoses:
    def __init__(self, pesos: frozenset[str], dimensoes: tuple[int, int] | None) -> None:
        self._pesos = pesos
        self._dimensoes = dimensoes
        self._primeiro: dict[str, Any] | None = None
        self._anterior: dict[str, Any] | None = None
        self.quadros = 0

    @classmethod
    def retomar(
        cls, pesos: frozenset[str], dimensoes: tuple[int, int] | None, estado: dict[str, Any] | None, quadros: int
    ) -> ValidadorPoses:
        """Um validador que continua de onde `estado()` parou, depois de `quadros` quadros."""
        validador = cls(pesos, dimensoes)
        if estado is not None:
            validador._primeiro = estado["primeiro"]
            validador._anterior = estado["anterior"]
        validador.quadros = quadros
        return validador

    def estado(self) -> dict[str, Any] | None:
        """O que o validador lembra, sem keypoints: o que todo quadro repete do primeiro e a posição do anterior."""
        if self._primeiro is None or self._anterior is None:
            return None
        return {
            "primeiro": {campo: self._primeiro[campo] for campo in ("source_id", "model", "image")},
            "anterior": {campo: self._anterior[campo] for campo in ("frame_index", "timestamp_ms")},
        }

    def _erro(self, motivo: str, codigo: str = "pose-invalida") -> ErroMidia:
        return ErroMidia(codigo, quadro=self.quadros, motivo=motivo)

    def linha(self, texto: bytes) -> dict[str, Any] | None:
        """Valida um quadro; devolve o quadro lido, ou `None` numa linha em branco."""
        if not texto.strip():
            return None
        try:
            quadro = json.loads(texto, parse_constant=_recusar_constante)
        except ValueError:
            raise self._erro("json") from None
        if not isinstance(quadro, dict) or not _validador().is_valid(quadro):
            raise self._erro("esquema")
        if any(not math.isfinite(v) for v in _numeros(quadro)):
            raise self._erro("esquema")
        if self._primeiro is None:
            if quadro["model"]["weights_sha256"] not in self._pesos:
                raise self._erro("modelo", "pose-modelo-nao-aprovado")
            imagem = (quadro["image"]["width"], quadro["image"]["height"])
            if self._dimensoes is not None and imagem != self._dimensoes:
                raise self._erro("dimensoes")
            self._primeiro = quadro
        else:
            for campo, motivo in (("source_id", "source_id"), ("model", "modelo"), ("image", "imagem")):
                if quadro[campo] != self._primeiro[campo]:
                    raise self._erro(motivo)
        if self._anterior is not None:
            if quadro["frame_index"] <= self._anterior["frame_index"]:
                raise self._erro("ordem")
            if quadro["timestamp_ms"] < self._anterior["timestamp_ms"]:
                raise self._erro("tempo")
        self._anterior = quadro
        self.quadros += 1
        return quadro

    def fim(self) -> str:
        """O SHA-256 dos pesos do modelo. Levanta se não veio nenhum quadro."""
        if self._primeiro is None:
            raise self._erro("vazio")
        modelo: str = self._primeiro["model"]["weights_sha256"]
        return modelo


def _numeros(valor: Any) -> Iterable[float]:
    if isinstance(valor, float):
        yield valor
    elif isinstance(valor, dict):
        for item in valor.values():
            yield from _numeros(item)
    elif isinstance(valor, list):
        for item in valor:
            yield from _numeros(item)


def descomprimir(trechos: Iterable[bytes]) -> Iterator[bytes]:
    """O NDJSON de keypoints guardado (gzip) de volta, aos pedaços; `zlib.error` se o gzip estiver truncado ou
    inválido. O tamanho já foi limitado no envio, e o objeto cifrado é autenticado."""
    descompressor = zlib.decompressobj(wbits=_GZIP)
    for trecho in trechos:
        dados = trecho
        while dados:
            yield descompressor.decompress(dados, _SAIDA)
            dados = descompressor.unconsumed_tail
    if not descompressor.eof or descompressor.unused_data:
        raise zlib.error("gzip incompleto")


def receber(
    trechos: Iterable[bytes],
    *,
    comprimido: bool,
    saida: Callable[[bytes], None],
    validador: ValidadorPoses,
    limite: int,
) -> Recebido:
    """Lê o corpo, manda o gzip para `saida` e valida cada linha. Levanta `ErroMidia` na primeira falha."""
    sha = hashlib.sha256()
    pendente = bytearray()
    total = 0
    descomprimido = 0

    def consumir(dados: bytes) -> None:
        nonlocal descomprimido
        descomprimido += len(dados)
        if descomprimido > DESCOMPRIMIDO_MAXIMO:
            raise ErroMidia("objeto-grande")
        sha.update(dados)
        pendente.extend(dados)
        while (fim := pendente.find(b"\n")) >= 0:
            validador.linha(bytes(pendente[:fim]))
            del pendente[: fim + 1]
        if len(pendente) > LINHA_MAXIMA:
            raise ErroMidia("pose-invalida", quadro=validador.quadros, motivo="linha-longa")

    def gzip_invalido() -> ErroMidia:
        return ErroMidia("pose-invalida", quadro=validador.quadros, motivo="gzip")

    descompressor = zlib.decompressobj(wbits=_GZIP) if comprimido else None
    compressor = None if comprimido else zlib.compressobj(level=6, wbits=_GZIP)
    for trecho in trechos:
        total += len(trecho)
        if total > limite:
            raise ErroMidia("objeto-grande")
        if descompressor is None:
            assert compressor is not None
            saida(compressor.compress(trecho))
            consumir(trecho)
            continue
        if descompressor.eof:
            raise gzip_invalido()  # dados depois do fim do gzip
        saida(trecho)
        dados = trecho
        try:
            while dados:
                consumir(descompressor.decompress(dados, _SAIDA))
                dados = descompressor.unconsumed_tail
        except zlib.error:
            raise gzip_invalido() from None
        if descompressor.unused_data:
            raise gzip_invalido()
    if descompressor is not None and not descompressor.eof:
        raise gzip_invalido()
    if compressor is not None:
        saida(compressor.flush())
    if pendente:
        validador.linha(bytes(pendente))
    modelo = validador.fim()
    return Recebido(sha256=sha.hexdigest(), quadros=validador.quadros, modelo_sha256=modelo)
