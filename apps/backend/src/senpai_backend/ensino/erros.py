"""Falhas do ensino, com `codigo` estável (F06-07b, #117).

Negações de acesso usam os códigos dos dojos (`nao-encontrado` e `sem-permissao`, Q8). A mensagem nunca tem o texto
de atividades, metas ou pareceres.
"""

from __future__ import annotations

# codigo -> status HTTP.
STATUS: dict[str, int] = {
    "atividade-cancelada": 409,
    "meta-encerrada": 409,
    "ligacao-invalida": 422,
}


class ErroEnsino(Exception):
    def __init__(self, codigo: str) -> None:
        super().__init__(codigo)
        self.codigo = codigo
        self.status = STATUS[codigo]
