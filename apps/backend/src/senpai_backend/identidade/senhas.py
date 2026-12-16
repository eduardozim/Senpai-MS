"""Senhas: argon2id e política (decisões N1 e P1; F06-03, #108).

- **Hash:** argon2id com o perfil da RFC 9106 para pouca memória (64 MiB, 3 iterações, 4 threads).
- **Política** (NIST SP 800-63B): de 12 a 128 caracteres depois da normalização NFKC, sem regras de composição,
  diferente do e-mail e fora da lista de senhas vazadas (F06-08a, #124; U3). A lista fica em
  `identidade/dados/senhas_vazadas.txt` (SecLists, MIT; ver o `.LICENSE` ao lado), com as senhas de 12 a 128
  caracteres em `casefold`; a comparação também ignora maiúsculas. O SHA-256 é conferido na primeira leitura:
  arquivo diferente impede o cadastro, em vez de aceitar senha sem conferir. `SENPAI_SENHAS_VAZADAS=0` desliga.
- **Tempo:** sem conta, o login confere um hash fictício, para responder no mesmo tempo.
"""

from __future__ import annotations

import hashlib
import unicodedata
from functools import cache
from importlib import resources

from argon2 import PasswordHasher, profiles
from argon2.exceptions import InvalidHashError, VerificationError

from senpai_backend.identidade.erros import ErroIdentidade

MINIMO = 12
MAXIMO = 128
VAZADAS_SHA256 = "e1e5d002f1b7144d4826ff33ac03fa25ce5e1bb214ffde9c82da2245190716fb"

_hasher = PasswordHasher.from_parameters(profiles.RFC_9106_LOW_MEMORY)


def normalizar(senha: str) -> str:
    return unicodedata.normalize("NFKC", senha)


@cache
def vazadas() -> frozenset[str]:
    bruto = resources.files("senpai_backend.identidade").joinpath("dados/senhas_vazadas.txt").read_bytes()
    bruto = bruto.replace(b"\r\n", b"\n")
    if hashlib.sha256(bruto).hexdigest() != VAZADAS_SHA256:
        raise RuntimeError("a lista de senhas vazadas não confere com o SHA-256 esperado")
    return frozenset(bruto.decode("utf-8").split("\n")[:-1])


def validar(senha: str, email: str, conferir_vazadas: bool = True) -> str:
    """Devolve a senha normalizada ou recusa com `senha-fraca`."""
    normal = normalizar(senha)
    if not MINIMO <= len(normal) <= MAXIMO or normal.casefold() == email.casefold():
        raise ErroIdentidade("senha-fraca")
    if conferir_vazadas and normal.casefold() in vazadas():
        raise ErroIdentidade("senha-fraca")
    return normal


def gerar_hash(senha: str) -> str:
    return _hasher.hash(normalizar(senha))


def conferir(hash_: str, senha: str) -> bool:
    try:
        return _hasher.verify(hash_, normalizar(senha))
    except (VerificationError, InvalidHashError):
        return False


def precisa_rehash(hash_: str) -> bool:
    return _hasher.check_needs_rehash(hash_)


@cache
def _ficticio() -> str:
    return _hasher.hash("senha-ficticia-so-para-igualar-o-tempo")


def conferir_ficticio(senha: str) -> None:
    """Gasta o mesmo tempo de um login com conta, sem conta."""
    conferir(_ficticio(), senha)
