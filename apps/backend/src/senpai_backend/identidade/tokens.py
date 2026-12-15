"""Tokens opacos e códigos de recuperação (F06-03, #108). O banco guarda só o hash.

- **Token** (sessão, confirmação e recuperação): 256 bits aleatórios; o banco guarda o SHA-256.
- **Código de recuperação do MFA:** 10 caracteres (cerca de 49 bits), no formato `XXXXX-XXXXX`. Por ter menos
  entropia, o banco guarda um HMAC com a chave do servidor, e não um SHA-256 simples.
"""

from __future__ import annotations

import hashlib
import secrets

QUANTIDADE_CODIGOS = 10
# Sem 0, O, 1, I, L e U, para não confundir na leitura.
_ALFABETO = "ABCDEFGHJKMNPQRSTVWXYZ23456789"


def novo() -> tuple[str, str]:
    """Um token novo e o SHA-256 dele."""
    token = secrets.token_urlsafe(32)
    return token, resumo(token)


def resumo(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def novos_codigos(quantidade: int = QUANTIDADE_CODIGOS) -> list[str]:
    codigos = []
    for _ in range(quantidade):
        texto = "".join(secrets.choice(_ALFABETO) for _ in range(10))
        codigos.append(f"{texto[:5]}-{texto[5:]}")
    return codigos


def normalizar_codigo(codigo: str) -> str:
    """Maiúsculas, sem hífen e sem espaços: aceita o código como o usuário digitar."""
    return "".join(codigo.split()).replace("-", "").upper()
