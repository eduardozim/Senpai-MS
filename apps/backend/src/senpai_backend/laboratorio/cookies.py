"""Leitura do arquivo de cookies da conta de download (F09 entrega 2, #299; decisões LJ1 a LJ7).

O arquivo é o `cookies.txt` do formato Netscape. Só as linhas do YouTube são guardadas: o exportador do navegador
costuma levar junto os cookies de outros sites. Nenhum erro daqui repete algo do arquivo.
"""

from __future__ import annotations

from datetime import datetime

from senpai_backend.laboratorio.erros import ErroLaboratorio

TAMANHO_MAXIMO = 512 * 1024
_CABECALHO = "# Netscape HTTP Cookie File"
_SO_HTTP = "#HttpOnly_"
_CAMPOS = 7
# O que o `yt-dlp` confere para dizer que há uma conta conectada: um cookie de cada grupo.
_LOGIN = (frozenset({"LOGIN_INFO"}), frozenset({"SAPISID", "__Secure-1PAPISID", "__Secure-3PAPISID"}))


def filtrar(texto: str, agora: datetime) -> str:
    """Só os cookies do YouTube, no mesmo formato. Recusa o arquivo sem conta conectada ou já vencido."""
    linhas: list[str] = []
    validade: dict[str, bool] = {}
    for bruta in texto.splitlines():
        linha = bruta.removeprefix(_SO_HTTP)
        campos = linha.split("\t")
        if linha.startswith("#") or len(campos) != _CAMPOS or not campos[4].isdecimal():
            continue
        dominio = campos[0].lstrip(".").lower()
        if dominio != "youtube.com" and not dominio.endswith(".youtube.com"):
            continue
        linhas.append(bruta)
        # Zero é o cookie de sessão, sem data de fim.
        vale = int(campos[4]) == 0 or int(campos[4]) > agora.timestamp()
        validade[campos[5]] = vale or validade.get(campos[5], False)
    if not linhas:
        raise ErroLaboratorio("cookies-invalidos")
    if not all(grupo & validade.keys() for grupo in _LOGIN):
        raise ErroLaboratorio("cookies-sem-conta")
    if not all(any(validade.get(nome, False) for nome in grupo) for grupo in _LOGIN):
        raise ErroLaboratorio("cookies-vencidos")
    return "\n".join([_CABECALHO, "", *linhas, ""])
