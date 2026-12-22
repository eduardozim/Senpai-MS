"""URLs temporárias do armazenamento em `/api/v1/objetos/{token}` (F06-05, #112; decisões R3 e R5).

- `PUT`: recebe o arquivo do vídeo ou, desde a A3 (Senpai_Mobile_Android#3), a foto da ficha (passo 2 do envio). Grava um temporário cifrado e confere tamanho, tipo e
  SHA-256 enquanto lê; não toca no banco. Uma origem fora de `SENPAI_API_ORIGENS` é recusada, como nas outras rotas.
- `GET`: entrega o vídeo decifrado, com `Range` (a tag `<video>` pede trechos). A exportação dos dados (ZIP, F06-07c2)
  vem como anexo (`Content-Disposition: attachment`). Os keypoints (F07-06a, #150) vêm inteiros, sem `Range`, no
  gzip em que foram guardados, com `Content-Encoding: gzip`: o navegador descomprime sozinho.

O token é a autorização, sem cookie, como uma URL pré-assinada do S3. Token adulterado, vencido ou de outra
operação responde 403 (`url-invalida`). O log registra o modelo da rota, nunca o token.
"""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import StreamingResponse

from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import conferir_origem, corpo_em_trechos
from senpai_backend.api.erros import documentar
from senpai_backend.armazenamento.local import ArmazenamentoLocal
from senpai_backend.armazenamento.urls import Operacao, Permissao, UrlInvalida, Urls
from senpai_backend.midia.erros import ErroMidia
from senpai_backend.midia.servico import TIPO_POSE, receber_video
from senpai_backend.privacidade.conta import TIPO_ZIP

router = APIRouter(prefix=f"{PREFIXO}/objetos", tags=["objetos"], dependencies=[Depends(conferir_origem)])

_INTERVALO = re.compile(r"bytes=(\d*)-(\d*)")


def intervalo(cabecalho: str | None, tamanho: int) -> tuple[int, int] | None:
    """O trecho pedido em `Range`, como (início, fim exclusivo); `None` para o arquivo inteiro.

    Só um intervalo por pedido. Sintaxe desconhecida ou vários intervalos valem o arquivo inteiro (RFC 9110,
    seção 14.2); um início além do fim responde 416.
    """
    if cabecalho is None:
        return None
    achado = _INTERVALO.fullmatch(cabecalho.strip())
    if achado is None or achado.groups() == ("", ""):
        return None
    inicio_txt, fim_txt = achado.groups()
    if not inicio_txt:
        sufixo = int(fim_txt)
        if sufixo == 0:
            raise _fora(tamanho)
        return max(tamanho - sufixo, 0), tamanho
    inicio = int(inicio_txt)
    if fim_txt and int(fim_txt) < inicio:
        return None
    if inicio >= tamanho:
        raise _fora(tamanho)
    return inicio, tamanho if not fim_txt else min(int(fim_txt) + 1, tamanho)


def _fora(tamanho: int) -> ErroMidia:
    return ErroMidia("intervalo-invalido", headers={"Content-Range": f"bytes */{tamanho}"})


def _servicos(request: Request) -> tuple[ArmazenamentoLocal, Urls]:
    armazenamento: ArmazenamentoLocal | None = request.app.state.armazenamento
    urls: Urls | None = request.app.state.urls
    if armazenamento is None or urls is None:
        raise ErroMidia("armazenamento-nao-configurado")
    return armazenamento, urls


def _permissao(urls: Urls, token: str, operacao: Operacao, request: Request) -> Permissao:
    try:
        return urls.conferir(token, operacao, request.app.state.relogio())
    except UrlInvalida:
        raise ErroMidia("url-invalida") from None


_CORPO_VIDEO: dict[str, Any] = {
    "requestBody": {
        "required": True,
        "description": "O arquivo do vídeo ou da foto, exatamente como declarado (tamanho, tipo e SHA-256).",
        "content": {
            t: {"schema": {"type": "string", "format": "binary"}}
            for t in ("video/mp4", "video/webm", "image/jpeg", "image/png", "image/webp")
        },
    }
}
_ERROS = {
    **documentar(403, "url-invalida", "origem-recusada"),
    **documentar(503, "armazenamento-nao-configurado"),
}


@router.put(
    "/{token}",
    status_code=204,
    summary="Recebe o arquivo do vídeo ou da foto da ficha pela URL de envio",
    openapi_extra=_CORPO_VIDEO,
    responses={
        **_ERROS,
        **documentar(413, "objeto-grande"),
        **documentar(415, "tipo-midia-invalido"),
        **documentar(422, "objeto-divergente"),
    },
)
def enviar(token: str, request: Request) -> Response:
    armazenamento, urls = _servicos(request)
    permissao = _permissao(urls, token, "enviar", request)
    assert permissao.tamanho is not None
    declarado = request.headers.get("content-length", "")
    if declarado.isdigit() and int(declarado) > permissao.tamanho:
        raise ErroMidia("objeto-grande")
    receber_video(armazenamento, permissao, corpo_em_trechos(request))
    return Response(status_code=204)


@router.get(
    "/{token}",
    summary="Entrega o vídeo pela URL de leitura; aceita Range",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "O vídeo inteiro, ou o ZIP da exportação",
            "content": {"video/mp4": {}, "video/webm": {}, "application/zip": {}, TIPO_POSE: {}},
        },
        206: {"description": "O trecho pedido em Range"},
        **_ERROS,
        **documentar(404, "nao-encontrado"),
        **documentar(416, "intervalo-invalido"),
    },
)
def ler(token: str, request: Request) -> StreamingResponse:
    armazenamento, urls = _servicos(request)
    permissao = _permissao(urls, token, "ler", request)
    try:
        objeto = armazenamento.abrir(permissao.chave, permissao.contexto.encode())
    except FileNotFoundError:
        raise ErroMidia("nao-encontrado") from None
    pose = permissao.tipo_midia == TIPO_POSE
    try:
        # Um trecho do gzip não serve sozinho: os keypoints vão sempre inteiros.
        trecho = None if pose else intervalo(request.headers.get("range"), objeto.tamanho)
    except ErroMidia:
        objeto.fechar()
        raise
    inicio, fim = (0, objeto.tamanho) if trecho is None else trecho
    headers = {
        "Accept-Ranges": "none" if pose else "bytes",
        "Content-Length": str(fim - inicio),
        "Content-Disposition": (
            'attachment; filename="senpai-exportacao.zip"' if permissao.tipo_midia == TIPO_ZIP else "inline"
        ),
        "Referrer-Policy": "no-referrer",
        "Cross-Origin-Resource-Policy": "same-origin",
    }
    if pose:
        headers["Content-Encoding"] = "gzip"
    if trecho is not None:
        headers["Content-Range"] = f"bytes {inicio}-{fim - 1}/{objeto.tamanho}"
    return StreamingResponse(
        objeto.trechos(inicio, fim),
        status_code=200 if trecho is None else 206,
        headers=headers,
        media_type=permissao.tipo_midia,
    )
