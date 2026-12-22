"""Porta da IA (A4, Senpai_Mobile_Android#3; ADR 0013): o domínio não importa SDK de nuvem.

`SENPAI_LLM_PROVEDOR` escolhe a implementação. Vazio (o padrão) desliga a IA: as rotas respondem `503 ia-indisponivel`
e nada é enviado. Nesta versão só existe `falso` (determinístico, sem rede); `anthropic`, `bedrock` e `foundry` entram
na A4b e na F12, cada um com a própria aprovação. Um valor desconhecido impede a API e o trabalhador de subir.
"""

from __future__ import annotations

from typing import Protocol

from senpai_backend.preparacao.ia.esquemas import ItemCatalogo, PedidoFicha

PROVEDOR_ENV = "SENPAI_LLM_PROVEDOR"
PROVEDORES = ("falso",)


class ProvedorIndisponivel(OSError):
    """O provedor não respondeu ou está sobrecarregado: passageiro, a tarefa volta à fila (como erro de disco)."""


class ProvedorLlm(Protocol):
    """Devolve a resposta crua do modelo; quem chama valida com `esquemas.validar_ficha` e `validar_leitura`."""

    def gerar_ficha(self, pedido: PedidoFicha) -> object: ...

    def ler_ficha(self, foto: bytes, tipo_midia: str, catalogo: list[ItemCatalogo]) -> object: ...


def nome(valor: str) -> str | None:
    """O provedor configurado, ou nulo (IA desligada). `ValueError` se for desconhecido."""
    valor = valor.strip()
    if not valor:
        return None
    if valor not in PROVEDORES:
        raise ValueError(f"{PROVEDOR_ENV} precisa ser vazio ou um de: {', '.join(PROVEDORES)}")
    return valor


def criar(provedor: str | None) -> ProvedorLlm | None:
    if provedor is None:
        return None
    from senpai_backend.preparacao.ia.falso import ProvedorFalso

    assert provedor == "falso"
    return ProvedorFalso()
