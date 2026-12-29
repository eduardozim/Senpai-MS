"""Busca no YouTube com o `yt-dlp`, sem baixar nada e sem conta (F09-2b-1, #299; decisões LI4, LK4 e LK6).

Uma tentativa por consulta: se o YouTube recusar, quem chama encerra a rodada. A verificação de certificado fica
sempre ligada; o `truststore` usa os certificados do Windows, onde o antivírus instala o dele.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from typing import Any
from urllib.parse import quote

_ID_VIDEO = re.compile(r"[A-Za-z0-9_-]{11}")
_ID_CANAL = re.compile(r"UC[A-Za-z0-9_-]{22}")
TITULO_MAXIMO = 300
NOME_MAXIMO = 200
DURACAO_MAXIMA_S = 7 * 24 * 3600
_RECUSAS = ("not a bot", "sign in", "too many requests", "unusual traffic", "captcha")


class YouTubeRecusou(Exception):
    """O YouTube pediu login, limitou ou bloqueou o pedido."""


class SemConexao(Exception):
    """Não foi possível chegar ao YouTube."""


class SemResultado(Exception):
    """O canal não existe ou não tem vídeos."""


class ErroYouTube(Exception):
    """Outra falha. A mensagem é só o nome do erro, sem o texto dele, que pode ter títulos e endereços."""


class _Mudo:
    """O `yt-dlp` escreveria títulos e endereços; nada dele vai para a tela nem para o log."""

    def debug(self, _: str) -> None: ...
    def info(self, _: str) -> None: ...
    def warning(self, _: str) -> None: ...
    def error(self, _: str) -> None: ...


OPCOES: dict[str, Any] = {
    "logger": _Mudo(),
    "quiet": True,
    "no_warnings": True,
    "noprogress": True,
    "skip_download": True,
    "extract_flat": "in_playlist",
    "retries": 0,
    "extractor_retries": 0,
    "socket_timeout": 20,
    "cachedir": False,
}


def extrair(endereco: str, opcoes: dict[str, Any]) -> dict[str, Any]:
    import yt_dlp  # aqui, porque o CI testa o resto sem ele

    with yt_dlp.YoutubeDL(opcoes) as ydl:
        info: dict[str, Any] = ydl.extract_info(endereco, download=False)
        # A lista vem aos poucos: percorrê-la aqui faz os erros de rede saírem por aqui também.
        return dict(info, entries=list(info.get("entries") or []))


def _cadeia(erro: BaseException) -> Iterator[BaseException]:
    vistos: list[BaseException] = []
    fila: list[object] = [erro]
    while fila:
        atual = fila.pop(0)
        if not isinstance(atual, BaseException) or any(atual is visto for visto in vistos):
            continue
        vistos.append(atual)
        yield atual
        exc_info = getattr(atual, "exc_info", None)
        fila += [exc_info[1] if isinstance(exc_info, tuple) else None, getattr(atual, "cause", None)]
        fila += [atual.__cause__, atual.__context__]


def classificar(erro: Exception) -> Exception:
    """Traduz o erro do `yt-dlp` pelo tipo e pelo código HTTP; pelo texto, só para reconhecer uma recusa."""
    cadeia = list(_cadeia(erro))
    codigos = {getattr(e, "status", None) for e in cadeia}
    textos = " ".join(str(e) for e in cadeia).lower()
    if codigos & {401, 403, 429} or any(sinal in textos for sinal in _RECUSAS):
        return YouTubeRecusou()
    if 404 in codigos or "does not have a videos tab" in textos or "does not exist" in textos:
        return SemResultado()
    if any(isinstance(e, OSError) or type(e).__name__ in {"TransportError", "SSLError"} for e in cadeia):
        return SemConexao()
    return ErroYouTube(type(cadeia[-1]).__name__)


def _texto(valor: object, maximo: int) -> str:
    return " ".join(str(valor or "").split())[:maximo].strip()


def _achado(entrada: dict[str, Any], lista: dict[str, Any]) -> dict[str, Any] | None:
    """Um item da lista no formato da API; None se faltar algum dado, como nos vídeos privados."""
    video, titulo = str(entrada.get("id") or ""), _texto(entrada.get("title"), TITULO_MAXIMO)
    canal = str(entrada.get("channel_id") or lista.get("channel_id") or "")
    nome = _texto(entrada.get("channel") or entrada.get("uploader") or lista.get("channel"), NOME_MAXIMO)
    if not (_ID_VIDEO.fullmatch(video) and _ID_CANAL.fullmatch(canal) and titulo and nome):
        return None
    duracao = int(entrada.get("duration") or 0)
    return {
        "youtube_id": video,
        "titulo": titulo,
        "duracao_s": duracao if 0 < duracao <= DURACAO_MAXIMA_S else None,
        "canal_youtube_id": canal,
        "canal_nome": nome,
    }


class YouTube:
    def __init__(self, extrair: Callable[[str, dict[str, Any]], dict[str, Any]] = extrair) -> None:
        self._extrair = extrair

    def _lista(self, endereco: str, maximo: int | None = None) -> dict[str, Any]:
        opcoes = OPCOES if maximo is None else OPCOES | {"playlistend": maximo}
        try:
            return self._extrair(endereco, opcoes)
        except Exception as erro:  # noqa: BLE001 - o `yt-dlp` tem erros de várias famílias
            raise classificar(erro) from None

    @staticmethod
    def _achados(lista: dict[str, Any]) -> list[dict[str, Any]]:
        return [a for e in lista["entries"] if e and (a := _achado(e, lista)) is not None]

    def procurar(self, consulta: str, resultados: int) -> list[dict[str, Any]]:
        return self._achados(self._lista(f"ytsearch{resultados}:{consulta}"))

    def do_canal(self, youtube_id: str) -> list[dict[str, Any]]:
        """Todos os vídeos do canal (LK4), do mais novo para o mais antigo."""
        return self._achados(self._lista(f"https://www.youtube.com/channel/{youtube_id}/videos"))

    def identificar(self, apelido: str) -> tuple[str, str]:
        """O ID e o nome do canal que tem esse @apelido."""
        lista = self._lista(f"https://www.youtube.com/{quote(apelido, safe='@')}/videos", 1)
        youtube_id, nome = str(lista.get("channel_id") or ""), _texto(lista.get("channel"), NOME_MAXIMO)
        if not (_ID_CANAL.fullmatch(youtube_id) and nome):
            raise SemResultado
        return youtube_id, nome
