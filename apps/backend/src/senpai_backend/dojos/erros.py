"""Falhas de dojos, convites e vínculos, com `codigo` estável (F06-04, #110). A mensagem nunca tem e-mail nem token."""

from __future__ import annotations

# codigo -> status HTTP. Recurso de outro dojo responde 404, sem revelar se existe (Q8).
STATUS: dict[str, int] = {
    "nao-encontrado": 404,
    "sem-permissao": 403,
    "convite-invalido": 400,
    "convite-outro-email": 403,
    "convite-encerrado": 409,
    "ja-vinculado": 409,
    "kendoca-ja-vinculado": 409,
    "ultimo-gestor": 409,
}


class ErroDojo(Exception):
    def __init__(self, codigo: str) -> None:
        super().__init__(codigo)
        self.codigo = codigo
        self.status = STATUS[codigo]
