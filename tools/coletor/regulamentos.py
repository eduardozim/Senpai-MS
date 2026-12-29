"""Os 3 regulamentos oficiais que o legado usava (F09-2b-1, #299; decisão LI10).

Baixa o PDF, guarda uma cópia e calcula o SHA-256; o servidor diz se mudou. Nenhuma regra de Kendo muda por isso.
"""

from __future__ import annotations

import hashlib
import os
import ssl
import time
from collections.abc import Callable
from pathlib import Path

import httpx

FONTES = {
    "fik-regras-2021": "https://kendo.rs/files/202107-Regulations-of-Kendo-Shiai-and-Shinpan.pdf",
    "fik-revisao-2023": (
        "https://www.kendo.or.jp/wp/wp-content/uploads/2025/01/"
        "RevisionE-Regulations-of-Kendo-Shiai-and-Shinpan-20230726.pdf"
    ),
    "fik-manual-2025": (
        "https://www.kendo-fik.org/wp-content/uploads/2026/01/"
        "FIK-Handbook-for-Kendo-Shiai-and-Shinpan-Management-20250707.pdf"
    ),
}
TAMANHO_MAXIMO = 50 * 1024 * 1024
INTERVALO_S = 24 * 3600


class ErroRegulamento(Exception):
    """O arquivo não veio, ou não é um PDF."""


def _tls() -> ssl.SSLContext:
    import truststore  # os certificados do Windows; o CI testa o resto sem ele

    contexto: ssl.SSLContext = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    return contexto


def baixar(endereco: str, transporte: httpx.BaseTransport | None = None) -> bytes:
    dados = bytearray()
    try:
        with (
            httpx.Client(
                verify=True if transporte else _tls(), transport=transporte, timeout=60, follow_redirects=True
            ) as http,
            http.stream("GET", endereco) as resposta,
        ):
            resposta.raise_for_status()
            if resposta.url.scheme != "https":
                raise ErroRegulamento("o endereço levou para fora do HTTPS")
            for trecho in resposta.iter_bytes():
                dados += trecho
                if len(dados) > TAMANHO_MAXIMO:
                    raise ErroRegulamento("arquivo grande demais")
    except httpx.HTTPError as erro:
        raise ErroRegulamento(type(erro).__name__) from None
    if not dados.startswith(b"%PDF-"):
        raise ErroRegulamento("não é um PDF")
    return bytes(dados)


def conferir(
    pasta: Path, codigo: str, baixar: Callable[[str], bytes] = baixar, agora: Callable[[], float] = time.time
) -> tuple[str, int] | None:
    """O SHA-256 e o tamanho; None se já foi conferido nas últimas 24 horas. As versões antigas ficam na pasta."""
    if any(agora() - copia.stat().st_mtime < INTERVALO_S for copia in pasta.glob(f"{codigo}-*.pdf")):
        return None
    dados = baixar(FONTES[codigo])
    sha256 = hashlib.sha256(dados).hexdigest()
    pasta.mkdir(parents=True, exist_ok=True)
    copia = pasta / f"{codigo}-{sha256[:12]}.pdf"
    provisorio = copia.with_suffix(".parcial")
    provisorio.write_bytes(dados)
    provisorio.replace(copia)
    os.utime(copia, (agora(), agora()))
    return sha256, len(dados)
