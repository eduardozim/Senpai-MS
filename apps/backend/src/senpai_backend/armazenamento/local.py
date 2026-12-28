"""Armazenamento em pasta local (F06-05, #112; decisões N5 e R6).

- **Chaves:** só montadas aqui, com UUIDs; nunca com um nome enviado pelo usuário. Cada chave é conferida por
  expressão regular, e o caminho final precisa ficar dentro da raiz.
  - `dojos/{dojo}/videos/{video}`: vídeo concluído;
  - `dojos/{dojo}/poses/{pose}`: keypoints `pose.v1` em NDJSON com gzip;
  - `dojos/{dojo}/transmissoes/{transmissao}/{n}`: o pedaço `n` (8 dígitos) dos keypoints de uma transmissão ao
    vivo ainda aberta, em NDJSON sem gzip (F08-06a, #223; L8);
  - `laboratorio/poses/{extracao}/{n}`: o pedaço `n` das poses de um vídeo do laboratório, em NDJSON com gzip
    (F09-03, #299; LE5 e LE6);
  - `contas/{titular}/exportacoes/{exportacao}`: ZIP da exportação dos dados (F06-07c2, #118; T8);
  - `tmp/{id}`: vídeo enviado e ainda não conferido;
  - `tmp/.parcial-{id}`: arquivo em gravação, que só vira objeto quando termina (troca atômica).
- **Cifra:** todo objeto é gravado no formato de `cifra.py`. O conteúdo em claro nunca vai para o disco.
- **Durabilidade:** a de uma pasta; o backup é o do volume (riscos do plano da F06).
"""

from __future__ import annotations

import contextlib
import os
import re
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import BinaryIO

from senpai_backend.armazenamento.cifra import Cifrador, Decifrador, Embrulho

TEMPORARIOS = "tmp"
_PARCIAL = ".parcial-"
_UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
_CHAVE = re.compile(
    rf"^(dojos/{_UUID}/(videos|poses)/{_UUID}|dojos/{_UUID}/transmissoes/{_UUID}/[0-9]{{8}}"
    rf"|laboratorio/poses/{_UUID}/[0-9]{{8}}"
    rf"|contas/{_UUID}/(exportacoes|fotos)/{_UUID}|tmp/(\.parcial-)?[0-9a-f]{{32}})$"
)


def chave_video(dojo_id: uuid.UUID, video_id: uuid.UUID) -> str:
    return f"dojos/{dojo_id}/videos/{video_id}"


def chave_pose(dojo_id: uuid.UUID, pose_id: uuid.UUID) -> str:
    return f"dojos/{dojo_id}/poses/{pose_id}"


def chave_pedaco(dojo_id: uuid.UUID, transmissao_id: uuid.UUID, numero: int) -> str:
    """Pedaço de uma transmissão ao vivo (F08-06a, #223): fica só até a transmissão terminar."""
    return f"dojos/{dojo_id}/transmissoes/{transmissao_id}/{numero:08d}"


def chave_extracao(extracao_id: uuid.UUID, numero: int) -> str:
    """Pedaço das poses de um vídeo do laboratório de IA (F09-03, #299)."""
    return f"laboratorio/poses/{extracao_id}/{numero:08d}"


def chave_exportacao(titular_id: uuid.UUID, exportacao_id: uuid.UUID) -> str:
    return f"contas/{titular_id}/exportacoes/{exportacao_id}"


def chave_foto(usuario_id: uuid.UUID, foto_id: uuid.UUID) -> str:
    """Foto de ficha da preparação física (ADR 0013): fica só até o fim da leitura."""
    return f"contas/{usuario_id}/fotos/{foto_id}"


def chave_temporaria(objeto_id: uuid.UUID) -> str:
    return f"{TEMPORARIOS}/{objeto_id.hex}"


def contexto_video(video_id: uuid.UUID) -> bytes:
    return f"video:{video_id}".encode()


def contexto_pose(pose_id: uuid.UUID) -> bytes:
    return f"pose:{pose_id}".encode()


def contexto_transmissao(transmissao_id: uuid.UUID) -> bytes:
    return f"transmissao:{transmissao_id}".encode()


def contexto_extracao(extracao_id: uuid.UUID) -> bytes:
    return f"extracao:{extracao_id}".encode()


def contexto_foto(foto_id: uuid.UUID) -> bytes:
    return f"foto:{foto_id}".encode()


def contexto_exportacao(exportacao_id: uuid.UUID) -> bytes:
    return f"exportacao:{exportacao_id}".encode()


class ChaveInvalida(ValueError):
    pass


class Objeto:
    """Um objeto aberto para leitura. Feche com `fechar()`; `trechos()` fecha sozinho ao terminar."""

    def __init__(self, arquivo: BinaryIO, decifrador: Decifrador) -> None:
        self._arquivo = arquivo
        self._decifrador = decifrador
        self.tamanho = decifrador.tamanho

    def trechos(self, inicio: int = 0, fim: int | None = None) -> Iterator[bytes]:
        try:
            yield from self._decifrador.trechos(inicio, fim)
        finally:
            self.fechar()

    def fechar(self) -> None:
        self._arquivo.close()


class ArmazenamentoLocal:
    def __init__(self, raiz: Path, embrulho: Embrulho | None) -> None:
        """Sem `embrulho`, só lista e remove (a limpeza da linha de comando não precisa da chave)."""
        self.raiz = raiz
        self._embrulho = embrulho

    def _caminho(self, chave: str) -> Path:
        if not _CHAVE.fullmatch(chave):
            raise ChaveInvalida("chave fora do padrão")
        caminho = self.raiz.joinpath(*chave.split("/"))
        if not caminho.resolve().is_relative_to(self.raiz.resolve()):
            raise ChaveInvalida("chave fora da raiz")
        return caminho

    def _exigir_embrulho(self) -> Embrulho:
        if self._embrulho is None:
            raise RuntimeError("armazenamento sem chave: só lista e remove")
        return self._embrulho

    def conferir(self) -> None:
        """A raiz existe e aceita gravação. Levanta `OSError` se não."""
        pasta = self.raiz / TEMPORARIOS
        pasta.mkdir(parents=True, exist_ok=True)
        teste = pasta / f"{_PARCIAL}{uuid.uuid4().hex}"
        teste.write_bytes(b"")
        teste.unlink()

    @contextmanager
    def gravar(self, chave: str, contexto: bytes) -> Iterator[Cifrador]:
        """Grava um objeto. Ele só aparece em `chave` se o bloco terminar sem erro; senão, nada fica no disco."""
        embrulho = self._exigir_embrulho()
        destino = self._caminho(chave)
        parcial = self._caminho(f"{TEMPORARIOS}/{_PARCIAL}{uuid.uuid4().hex}")
        parcial.parent.mkdir(parents=True, exist_ok=True)
        arquivo = parcial.open("xb")
        try:
            cifrador = Cifrador(arquivo, embrulho, contexto)
            yield cifrador
            cifrador.finalizar()
            arquivo.flush()
            os.fsync(arquivo.fileno())
        except BaseException:
            arquivo.close()
            parcial.unlink(missing_ok=True)
            raise
        arquivo.close()
        destino.parent.mkdir(parents=True, exist_ok=True)
        os.replace(parcial, destino)

    def abrir(self, chave: str, contexto: bytes) -> Objeto:
        """Abre para leitura. `FileNotFoundError` se não existe; `ObjetoCorrompido` se não decifra."""
        embrulho = self._exigir_embrulho()
        caminho = self._caminho(chave)
        arquivo = caminho.open("rb")
        try:
            decifrador = Decifrador(arquivo, os.fstat(arquivo.fileno()).st_size, embrulho, contexto)
        except BaseException:
            arquivo.close()
            raise
        return Objeto(arquivo, decifrador)

    def existe(self, chave: str) -> bool:
        return self._caminho(chave).is_file()

    def mover(self, origem: str, destino: str) -> None:
        alvo = self._caminho(destino)
        alvo.parent.mkdir(parents=True, exist_ok=True)
        os.replace(self._caminho(origem), alvo)

    def remover(self, chave: str) -> None:
        self._caminho(chave).unlink(missing_ok=True)

    def remover_pedacos(self, dojo_id: uuid.UUID, transmissao_id: uuid.UUID, lotes: int) -> None:
        """Apaga os pedaços 0 a `lotes` de uma transmissão (o último pode ter sobrado de uma gravação interrompida) e a
        pasta dela, se ficou vazia."""
        for numero in range(lotes + 1):
            self.remover(chave_pedaco(dojo_id, transmissao_id, numero))
        with contextlib.suppress(OSError):
            self._caminho(chave_pedaco(dojo_id, transmissao_id, 0)).parent.rmdir()

    def remover_extracao(self, extracao_id: uuid.UUID) -> bool:
        """Apaga todos os pedaços das poses de um vídeo do laboratório, e a pasta deles. Diz se havia algum."""
        pasta = self._caminho(chave_extracao(extracao_id, 0)).parent
        if not pasta.is_dir():
            return False
        for arquivo in pasta.iterdir():
            self.remover(f"laboratorio/poses/{extracao_id}/{arquivo.name}")
        with contextlib.suppress(OSError):
            pasta.rmdir()
        return True

    def temporarios(self, antes: datetime) -> list[str]:
        """Chaves dos temporários (concluídos ou parciais) modificados antes de `antes`."""
        pasta = self.raiz / TEMPORARIOS
        if not pasta.is_dir():
            return []
        limite = antes.timestamp()
        chaves = []
        for arquivo in sorted(pasta.iterdir()):
            chave = f"{TEMPORARIOS}/{arquivo.name}"
            if _CHAVE.fullmatch(chave) and arquivo.is_file() and arquivo.stat().st_mtime < limite:
                chaves.append(chave)
        return chaves
