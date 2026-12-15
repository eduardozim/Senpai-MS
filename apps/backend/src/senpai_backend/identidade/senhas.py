"""Senhas: argon2id e política (decisões N1 e P1; F06-03, #108).

- **Hash:** argon2id com o perfil da RFC 9106 para pouca memória (64 MiB, 3 iterações, 4 threads).
- **Política** (NIST SP 800-63B): de 12 a 128 caracteres depois da normalização NFKC, sem regras de composição e
  diferente do e-mail. A lista de senhas vazadas fica para a F06-08.
- **Tempo:** sem conta, o login confere um hash fictício, para responder no mesmo tempo.
"""

from __future__ import annotations

import unicodedata
from functools import cache

from argon2 import PasswordHasher, profiles
from argon2.exceptions import InvalidHashError, VerificationError

from senpai_backend.identidade.erros import ErroIdentidade

MINIMO = 12
MAXIMO = 128

_hasher = PasswordHasher.from_parameters(profiles.RFC_9106_LOW_MEMORY)


def normalizar(senha: str) -> str:
    return unicodedata.normalize("NFKC", senha)


def validar(senha: str, email: str) -> str:
    """Devolve a senha normalizada ou recusa com `senha-fraca`."""
    normal = normalizar(senha)
    if not MINIMO <= len(normal) <= MAXIMO or normal.casefold() == email.casefold():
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
