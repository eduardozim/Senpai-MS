"""Uma rodada de busca (F09-2b-1, #299): canais colados, consultas, canais autorizados e regulamentos.

O log leva só contagens e tipos de erro (LK7): nada de títulos, nomes, IDs, chave ou cookies.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

import regulamentos
from servidor import BuscaEncerrada, ChaveRecusada, PedidoRecusado, SemServidor, Servidor
from youtube import ErroYouTube, SemConexao, SemResultado, YouTube, YouTubeRecusou

log = logging.getLogger("senpai.coletor")
PAUSA_S = 2.0

Conferir = Callable[[Path, str], tuple[str, int] | None]


class Parar(Exception):
    """Pediram para o coletor desligar. A busca continua aberta, e ele a retoma quando voltar."""


class Rodada:
    def __init__(
        self,
        servidor: Servidor,
        youtube: YouTube,
        pasta: Path,
        esperar: Callable[[float], None],
        conferir: Conferir = regulamentos.conferir,
    ) -> None:
        """`esperar` pausa e levanta `Parar` se pediram para desligar."""
        self._servidor = servidor
        self._youtube = youtube
        self._pasta = pasta
        self._esperar = esperar
        self._conferir = conferir

    def rodar(self, trabalho: dict[str, Any]) -> None:
        busca = trabalho["busca_id"]
        log.info("busca iniciada")
        aviso = None
        try:
            self._procurar(busca, trabalho)
        except YouTubeRecusou:
            aviso = "youtube-recusou"
        except SemConexao:
            aviso = "sem-conexao"
        except BuscaEncerrada:
            log.info("busca cancelada na tela")
            return
        except (Parar, SemServidor, ChaveRecusada):
            raise
        except Exception as erro:  # noqa: BLE001
            # Fecha a busca em vez de deixá-la aberta e repetir a mesma falha para sempre.
            log.error("falha inesperada: %s", _tipo(erro))
            aviso = "outro"
        if aviso != "sem-conexao":
            self._regulamentos()
        try:
            resumo = self._servidor.encerrar(busca, aviso)
        except BuscaEncerrada:
            log.info("busca cancelada na tela")
            return
        log.info(
            "busca encerrada: canais novos %d, vídeos novos %d, aviso %s",
            resumo["canais_novos"],
            resumo["videos_novos"],
            aviso or "nenhum",
        )

    def _procurar(self, busca: str, trabalho: dict[str, Any]) -> None:
        for canal in trabalho["a_identificar"]:
            try:
                youtube_id, nome = self._youtube.identificar(canal["apelido"])
                self._servidor.identificar(busca, canal["id"], youtube_id, nome)
            except SemResultado:
                log.warning("um canal colado não foi encontrado no YouTube")
            except PedidoRecusado as erro:
                # Por exemplo, o canal foi rejeitado na tela enquanto a busca andava.
                log.warning("um canal colado não foi identificado: %s", erro)
            self._esperar(PAUSA_S)

        ajustes = trabalho["ajustes"]
        falhas = 0
        passos = [partial(self._youtube.procurar, c, ajustes["resultados"]) for c in ajustes["consultas"]]
        passos += [partial(self._youtube.do_canal, c["youtube_id"]) for c in trabalho["autorizados"]]
        for passo in passos:
            try:
                achados = passo()
            except SemResultado:
                achados = []
            except ErroYouTube as erro:
                falhas += 1
                log.warning("uma consulta falhou: %s", erro)
                achados = []
            self._servidor.achados(busca, achados)
            self._esperar(PAUSA_S)
        log.info("consultas: %d, com falha: %d", len(passos), falhas)
        if passos and falhas == len(passos):
            raise ErroYouTube("todas as consultas falharam")

    def _regulamentos(self) -> None:
        """Uma falha aqui não interrompe a busca: tenta de novo na próxima rodada."""
        for codigo in regulamentos.FONTES:
            try:
                achado = self._conferir(self._pasta / "regulamentos", codigo)
                if achado is not None:
                    mudou = self._servidor.regulamento(codigo, *achado)
                    log.info("regulamento %s conferido, %s", codigo, "já mudou" if mudou else "sem mudança")
            except (regulamentos.ErroRegulamento, PedidoRecusado, OSError) as erro:
                log.warning("regulamento %s não conferido: %s", codigo, _tipo(erro))


def _tipo(erro: Exception) -> str:
    """Os erros daqui têm mensagens sem dados; dos outros, só o tipo."""
    conhecidos = (regulamentos.ErroRegulamento, PedidoRecusado, ErroYouTube)
    return str(erro) if isinstance(erro, conhecidos) and str(erro) else type(erro).__name__
