"""Falhas da administração da plataforma, com `codigo` estável (F06-08b, #126). A mensagem nunca tem e-mail."""

from __future__ import annotations

STATUS: dict[str, int] = {
    "sem-permissao": 403,
    "nao-encontrado": 404,
    "situacao-incompativel": 409,
}


class ErroAdministracao(Exception):
    def __init__(self, codigo: str) -> None:
        super().__init__(codigo)
        self.codigo = codigo
        self.status = STATUS[codigo]
