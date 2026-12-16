"""Falhas do compartilhamento e das revisões, com `codigo` estável (F06-07a, #116).

Negações de acesso usam os códigos dos dojos (`nao-encontrado` e `sem-permissao`, Q8). A mensagem nunca tem e-mail
nem o texto das notas.
"""

from __future__ import annotations

# codigo -> status HTTP.
STATUS: dict[str, int] = {
    "destinatario-invalido": 422,
    "compartilhamento-encerrado": 409,
    "compartilhamento-conflito": 409,
    "evento-sem-avaliacao": 409,
    "revisao-invalida": 422,
}


class ErroCompartilhamento(Exception):
    def __init__(self, codigo: str) -> None:
        super().__init__(codigo)
        self.codigo = codigo
        self.status = STATUS[codigo]
