"""Recusas da preparação física, com `codigo` estável: backup (A2, Senpai_Mobile_Android#2), fotos e IA (A3 + A4,
Senpai_Mobile_Android#3). Nunca com o conteúdo do documento, do pedido ou da foto.

As falhas das tarefas de IA, gravadas em `tarefa.erro`, ficam em `senpai_backend.analises.erros.FALHAS`.
"""

from __future__ import annotations

# codigo -> status HTTP.
STATUS: dict[str, int] = {
    "nao-encontrado": 404,
    "consentimento-do-responsavel": 403,
    "versao-divergente": 412,
    "versao-ausente": 428,
    "objeto-grande": 413,
    "documento-invalido": 422,
    # Fotos e IA (A3 + A4).
    "consentimento-ausente": 403,
    "termo-desatualizado": 409,
    "foto-nao-enviada": 409,
    "foto-indisponivel": 409,
    "objeto-divergente": 422,
    "ia-indisponivel": 503,
}


class ErroPreparacao(Exception):
    def __init__(self, codigo: str) -> None:
        super().__init__(codigo)
        self.codigo = codigo
        self.status = STATUS[codigo]
