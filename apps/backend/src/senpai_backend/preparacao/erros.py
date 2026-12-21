"""Falhas do backup da preparação física, com `codigo` estável (A2, Senpai_Mobile_Android#2). Nunca com o conteúdo do documento."""

from __future__ import annotations

# codigo -> status HTTP.
STATUS: dict[str, int] = {
    "nao-encontrado": 404,
    "consentimento-do-responsavel": 403,
    "versao-divergente": 412,
    "versao-ausente": 428,
    "objeto-grande": 413,
    "documento-invalido": 422,
}


class ErroPreparacao(Exception):
    def __init__(self, codigo: str) -> None:
        super().__init__(codigo)
        self.codigo = codigo
        self.status = STATUS[codigo]
