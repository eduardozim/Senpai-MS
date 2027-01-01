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
    # Lutadores marcados e golpes sugeridos (F09 entrega 3, #310).
    "extracao-nao-concluida": 409,
    "sem-lutadores": 409,
    "acompanhamento-aberto": 409,
    "poses-ilegiveis": 409,
    "marca-invalida": 422,
    # Fila de Curadoria (F09 entrega 3, 3b-1, #322).
    "sugestao-substituida": 409,
    "golpe-respondido": 409,
    "resposta-corrigida": 409,
    # Golpes marcados na luta (3b-4, #332).
    "golpe-ja-marcado": 409,
    "instante-invalido": 422,
    # Busca de vídeos (F09 entrega 2, #299).
    "chave-invalida": 401,
    "coletor-sem-chave": 409,
    "busca-aberta": 409,
    "busca-encerrada": 409,
    "canal-repetido": 409,
    "canal-nao-identificado": 409,
    "canal-ja-identificado": 409,
    "canal-nao-autorizado": 409,
    "canal-invalido": 422,
    "licenca-ja-vencida": 422,
    "cookies-invalidos": 422,
    "cookies-sem-conta": 422,
    "cookies-vencidos": 422,
}


class ErroLaboratorio(Exception):
    def __init__(self, codigo: str) -> None:
        super().__init__(codigo)
        self.codigo = codigo
        self.status = STATUS[codigo]
