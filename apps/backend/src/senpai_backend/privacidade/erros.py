"""Falhas da privacidade, com `codigo` estável (F06-07c1, #118).

Negações de acesso a um dojo usam os códigos dos dojos (`nao-encontrado` e `sem-permissao`, Q8). A mensagem nunca tem
e-mail, nome, data de nascimento ou token.
"""

from __future__ import annotations

# codigo -> status HTTP.
STATUS: dict[str, int] = {
    "nao-encontrado": 404,
    "token-invalido": 400,
    "termo-desatualizado": 409,
    "consentimento-do-responsavel": 403,
    "consentimento-ausente": 403,
    "consentimento-encerrado": 409,
    "consentimento-conflito": 409,
    "responsavel-menor": 403,
    "responsavel-outro-email": 403,
    # Exportação (F06-07c2, #118; T8).
    "exportacao-em-andamento": 409,
    "exportacao-indisponivel": 409,
}


class ErroPrivacidade(Exception):
    def __init__(self, codigo: str) -> None:
        super().__init__(codigo)
        self.codigo = codigo
        self.status = STATUS[codigo]
