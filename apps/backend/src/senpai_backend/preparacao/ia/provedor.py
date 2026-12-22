"""Porta da IA (A4, Senpai_Mobile_Android#3; A4b, #4; ADR 0013): o domínio não importa SDK de nuvem.

`SENPAI_LLM_PROVEDOR` escolhe a implementação. Vazio (o padrão) desliga a IA: as rotas respondem `503 ia-indisponivel`
e nada é enviado. `falso` é determinístico, sem rede (testes e CI); `anthropic` (A4b) chama a API do Claude com o SDK
oficial, que vem no extra opcional `[ia]`. `bedrock` e `foundry` entram na F12, cada um com a própria aprovação. Um
valor desconhecido, `anthropic` sem o SDK instalado ou `falso` com `SENPAI_AMBIENTE=producao` impedem a API e o
trabalhador de subir.

Com o `anthropic`:
- `SENPAI_LLM_MODELO`, padrão `claude-opus-5-5`;
- `SENPAI_LLM_ESFORCO`, `low`, `medium` (padrão), `high`, `xhigh` ou `max`;
- a credencial é a do SDK: `ant auth login` no PC de desenvolvimento ou `ANTHROPIC_API_KEY` no `.env` (fora do Git);
  nunca no app (D-002 do app) nem no repositório.

`SENPAI_LLM_LIMITE_GLOBAL_DIA`, de 1 a 10000, padrão 30: tarefas de IA criadas por dia (UTC) no servidor inteiro, de
todas as pessoas, com qualquer provedor; acima dele, `503 ia-indisponivel`. Vale até a A5 trazer os limites por pessoa.
"""

from __future__ import annotations

import importlib.util
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from senpai_backend.preparacao.ia.esquemas import ItemCatalogo, PedidoFicha

PROVEDOR_ENV = "SENPAI_LLM_PROVEDOR"
MODELO_ENV = "SENPAI_LLM_MODELO"
ESFORCO_ENV = "SENPAI_LLM_ESFORCO"
LIMITE_ENV = "SENPAI_LLM_LIMITE_GLOBAL_DIA"
AMBIENTE_ENV = "SENPAI_AMBIENTE"
PROVEDORES = ("falso", "anthropic")
ESFORCOS = ("low", "medium", "high", "xhigh", "max")
AMBIENTES = ("", "desenvolvimento", "producao")
MODELO_PADRAO = "claude-opus-5-5"
ESFORCO_PADRAO = "medium"
LIMITE_PADRAO = 30
LIMITE_MAX = 10_000


class ProvedorIndisponivel(OSError):
    """O provedor não respondeu ou está sobrecarregado: passageiro, a tarefa volta à fila (como erro de disco)."""


class ProvedorLlm(Protocol):
    """Devolve a resposta crua do modelo; quem chama valida com `esquemas.validar_ficha` e `validar_leitura`.

    Recusa do modelo ou resposta que não é JSON levantam `esquemas.RespostaInvalida` (definitivo); provedor fora do ar,
    `ProvedorIndisponivel` (passageiro).
    """

    def gerar_ficha(self, pedido: PedidoFicha) -> object: ...

    def ler_ficha(self, foto: bytes, tipo_midia: str, catalogo: list[ItemCatalogo]) -> object: ...


@dataclass(frozen=True)
class ConfigIa:
    """Parâmetros da IA ligada; o nome do provedor fica em `Configuracao.llm_provedor`."""

    modelo: str = MODELO_PADRAO
    esforco: str = ESFORCO_PADRAO
    limite_global_dia: int = LIMITE_PADRAO


def nome(valor: str, ambiente: str = "") -> str | None:
    """O provedor configurado, ou nulo (IA desligada). `ValueError` se for desconhecido ou proibido no ambiente."""
    valor = valor.strip()
    if ambiente.strip() not in AMBIENTES:
        raise ValueError(f"{AMBIENTE_ENV} precisa ser vazio, desenvolvimento ou producao")
    if not valor:
        return None
    if valor not in PROVEDORES:
        raise ValueError(f"{PROVEDOR_ENV} precisa ser vazio ou um de: {', '.join(PROVEDORES)}")
    if valor == "falso" and ambiente.strip() == "producao":
        raise ValueError(f"{PROVEDOR_ENV}=falso não vale com {AMBIENTE_ENV}=producao")
    if valor == "anthropic" and importlib.util.find_spec("anthropic") is None:
        raise ValueError(f"{PROVEDOR_ENV}=anthropic precisa do SDK: instale o backend com o extra [ia]")
    return valor


def carregar(source: Mapping[str, str]) -> ConfigIa:
    """Modelo, esforço e teto global. `ValueError` com um valor fora do permitido."""
    modelo = source.get(MODELO_ENV, "").strip() or MODELO_PADRAO
    if not modelo.startswith("claude-") or not modelo.replace("-", "").replace(".", "").isalnum():
        raise ValueError(f"{MODELO_ENV} precisa ser o ID de um modelo Claude, como {MODELO_PADRAO}")
    esforco = source.get(ESFORCO_ENV, "").strip() or ESFORCO_PADRAO
    if esforco not in ESFORCOS:
        raise ValueError(f"{ESFORCO_ENV} precisa ser um de: {', '.join(ESFORCOS)}")
    limite = source.get(LIMITE_ENV, "").strip()
    if limite and (not limite.isdigit() or not 1 <= int(limite) <= LIMITE_MAX):
        raise ValueError(f"{LIMITE_ENV} precisa ser um inteiro de 1 a {LIMITE_MAX}")
    return ConfigIa(modelo=modelo, esforco=esforco, limite_global_dia=int(limite) if limite else LIMITE_PADRAO)


def criar(provedor: str | None, config: ConfigIa | None = None) -> ProvedorLlm | None:
    if provedor is None:
        return None
    if provedor == "anthropic":
        from senpai_backend.preparacao.ia.provedor_anthropic import ProvedorAnthropic

        return ProvedorAnthropic.do_ambiente(config or ConfigIa())
    from senpai_backend.preparacao.ia.falso import ProvedorFalso

    assert provedor == "falso"
    return ProvedorFalso()
