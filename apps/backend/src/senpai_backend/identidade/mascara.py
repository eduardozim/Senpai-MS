"""E-mail mascarado, para quem não pode ver o endereço (#281; CT3 e PC1)."""

from __future__ import annotations


def mascarar(email: str) -> str:
    """Só a primeira letra e o domínio."""
    local, _, dominio = email.partition("@")
    return f"{local[:1]}•••@{dominio}"
