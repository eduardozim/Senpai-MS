"""A chave do coletor, protegida pelo Windows (F09-2b-1, #299; decisões LI2 e LK2).

Usa a DPAPI (`CryptProtectData`): só o mesmo usuário do Windows, neste computador, consegue ler o arquivo de volta.
Não há dependência nova nem senha para guardar. Nenhum erro daqui repete a chave.
"""

from __future__ import annotations

import ctypes
import re
import sys
from pathlib import Path

ARQUIVO = "chave.bin"
_FORMATO = re.compile(r"[A-Za-z0-9_-]{43}")
_FINALIDADE = b"senpai/coletor/chave/v1"
_SEM_JANELA = 0x1  # CRYPTPROTECT_UI_FORBIDDEN


class ErroCofre(Exception):
    """A chave não pôde ser guardada ou lida."""


class _Blob(ctypes.Structure):
    _fields_ = [("tamanho", ctypes.c_uint32), ("dados", ctypes.POINTER(ctypes.c_char))]


def _dpapi(funcao: str, entrada: bytes) -> bytes:
    if sys.platform != "win32":
        raise ErroCofre("a chave só pode ser guardada no Windows")

    def blob(dados: bytes) -> _Blob:
        return _Blob(
            len(dados), ctypes.cast(ctypes.create_string_buffer(dados, len(dados)), ctypes.POINTER(ctypes.c_char))
        )

    saida = _Blob()
    chamada = getattr(ctypes.WinDLL("crypt32", use_last_error=True), funcao)
    chamada.restype = ctypes.c_int
    if not chamada(
        ctypes.byref(blob(entrada)), None, ctypes.byref(blob(_FINALIDADE)), None, None, _SEM_JANELA, ctypes.byref(saida)
    ):
        raise ErroCofre("o Windows não aceitou proteger ou abrir a chave")
    try:
        return ctypes.string_at(saida.dados, saida.tamanho)
    finally:
        liberar = ctypes.WinDLL("kernel32").LocalFree
        liberar.argtypes = [ctypes.c_void_p]
        liberar(saida.dados)


def valida(chave: str) -> bool:
    return _FORMATO.fullmatch(chave) is not None


def guardar(pasta: Path, chave: str) -> None:
    if not valida(chave):
        raise ErroCofre("isto não parece uma chave do coletor")
    protegida = _dpapi("CryptProtectData", chave.encode("ascii"))
    pasta.mkdir(parents=True, exist_ok=True)
    provisorio = pasta / f"{ARQUIVO}.novo"
    provisorio.write_bytes(protegida)
    provisorio.replace(pasta / ARQUIVO)


def ler(pasta: Path) -> str | None:
    """A chave guardada, ou None se não houver."""
    try:
        protegida = (pasta / ARQUIVO).read_bytes()
    except FileNotFoundError:
        return None
    return _dpapi("CryptUnprotectData", protegida).decode("ascii")


def esquecer(pasta: Path) -> bool:
    try:
        (pasta / ARQUIVO).unlink()
    except FileNotFoundError:
        return False
    return True
