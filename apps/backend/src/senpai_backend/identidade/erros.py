"""Falhas da identidade, com `codigo` estável (F06-03, #108). A mensagem nunca tem e-mail, senha, token ou código."""

from __future__ import annotations

# codigo -> status HTTP
STATUS: dict[str, int] = {
    "email-invalido": 422,
    "senha-fraca": 422,
    "data-nascimento-invalida": 422,
    "menor-requer-responsavel": 403,
    "responsavel-invalido": 422,
    "aguardando-responsavel": 403,
    "token-invalido": 400,
    "credenciais-invalidas": 401,
    "email-nao-confirmado": 403,
    "conta-suspensa": 403,
    "nao-autenticado": 401,
    "sessao-expirada": 401,
    "codigo-mfa-invalido": 401,
    "mfa-ja-ativo": 409,
    "mfa-nao-configurado": 409,
    "sessao-nao-encontrada": 404,
    "muitas-tentativas": 429,
    # Celular confiável (#287).
    "entrada-invalida": 422,
    "confirmacao-antiga": 403,
    "limite-de-celulares": 409,
    "celular-nao-encontrado": 404,
    "assinatura-invalida": 401,
    "desafio-vencido": 401,
    # Exclusão da conta (F06-07c2, #118; T10).
    "reautenticacao-invalida": 403,
    "exclusao-pendente": 403,
    "exclusao-em-andamento": 409,
    "exclusao-em-execucao": 409,
    "ultimo-gestor": 409,
}


class ErroIdentidade(Exception):
    def __init__(self, codigo: str, *, retry_apos: int | None = None) -> None:
        super().__init__(codigo)
        self.codigo = codigo
        self.status = STATUS[codigo]
        self.retry_apos = retry_apos


class ConfigIdentidadeError(ValueError):
    """Configuração da identidade inválida. A mensagem cita a variável, nunca o valor."""
