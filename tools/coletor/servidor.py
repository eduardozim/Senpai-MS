"""O que o coletor pede à API, em `/api/v1/coletor` (F09-2b-1, #299).

Só fala com este computador: a chave vai sem HTTPS, então um endereço de outra máquina é recusado.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Self
from urllib.parse import urlsplit

import httpx

ENDERECO = "http://127.0.0.1:8080"
ACHADOS_POR_ENVIO = 200


class SemServidor(Exception):
    """O sistema está desligado ou não respondeu direito."""


class ChaveRecusada(Exception):
    """A chave foi cancelada, trocada, ou é de uma conta que deixou de ser administradora."""


class BuscaEncerrada(Exception):
    """A busca foi cancelada na tela, ou já terminou."""


class PedidoRecusado(Exception):
    """Outra recusa da API. A mensagem é só o código do erro, que não tem dados."""


class Servidor:
    def __init__(self, chave: str, endereco: str = ENDERECO, transporte: httpx.BaseTransport | None = None) -> None:
        if urlsplit(endereco).hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("o coletor só fala com o sistema deste computador")
        self._http = httpx.Client(
            base_url=f"{endereco}/api/v1/coletor",
            headers={"Authorization": f"Bearer {chave}"},
            timeout=30,
            # Sem proxy nem credencial de arquivo do sistema: a chave não sai deste computador.
            trust_env=False,
            transport=transporte,
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self._http.close()

    def _pedir(self, metodo: str, caminho: str, corpo: object = None) -> Any:
        try:
            resposta = self._http.request(metodo, caminho, json=corpo)
        except httpx.HTTPError as erro:
            raise SemServidor(type(erro).__name__) from None
        if resposta.is_success:
            return resposta.json() if resposta.content else None
        if resposta.status_code >= 500:
            raise SemServidor(f"HTTP {resposta.status_code}")
        try:
            codigo = str(resposta.json()["codigo"])
        except (ValueError, KeyError, TypeError):
            codigo = f"HTTP {resposta.status_code}"
        if resposta.status_code == 401:
            raise ChaveRecusada
        if codigo == "busca-encerrada":
            raise BuscaEncerrada
        raise PedidoRecusado(codigo)

    def proxima(self, *, agendada: bool = False) -> dict[str, Any] | None:
        trabalho: dict[str, Any] | None = self._pedir("POST", "/buscas/proxima", {"agendada": agendada})["trabalho"]
        return trabalho

    def achados(self, busca: str, itens: Sequence[dict[str, Any]]) -> None:
        for inicio in range(0, len(itens), ACHADOS_POR_ENVIO):
            corpo = {"achados": list(itens[inicio : inicio + ACHADOS_POR_ENVIO])}
            self._pedir("POST", f"/buscas/{busca}/achados", corpo)

    def identificar(self, busca: str, canal: str, youtube_id: str, nome: str) -> None:
        corpo = {"youtube_id": youtube_id, "nome": nome}
        self._pedir("POST", f"/buscas/{busca}/canais/{canal}/identificar", corpo)

    def encerrar(self, busca: str, aviso: str | None) -> dict[str, Any]:
        resumo: dict[str, Any] = self._pedir("POST", f"/buscas/{busca}/encerrar", {"aviso": aviso})
        return resumo

    def regulamento(self, codigo: str, sha256: str, tamanho_bytes: int) -> bool:
        """Se o arquivo mudou desde a primeira conferência."""
        corpo = {"sha256": sha256, "tamanho_bytes": tamanho_bytes}
        return self._pedir("PUT", f"/regulamentos/{codigo}", corpo)["mudou_em"] is not None
