"""Falhas do laboratório, com `codigo` estável (F09-02, #278). A mensagem nunca tem nome de canal nem endereço."""

from __future__ import annotations

STATUS: dict[str, int] = {
    "sem-permissao": 403,
    "nao-encontrado": 404,
    "fonte-com-videos": 409,
    "licenca-retirada": 409,
    "licenca-outra-fonte": 409,
    "video-repetido": 409,
    "video-retirado": 409,
    "video-sem-bloqueio": 409,
    "id-youtube-incompativel": 422,
    # Extração das poses (F09-03, #299).
    "video-sem-marca": 409,
    "extracao-bloqueada": 409,
    "extracao-concluida": 409,
    "extracao-encerrada": 409,
    "pedaco-fora-de-ordem": 409,
    "pedaco-divergente": 409,
}


class ErroLaboratorio(Exception):
    def __init__(self, codigo: str) -> None:
        super().__init__(codigo)
        self.codigo = codigo
        self.status = STATUS[codigo]
