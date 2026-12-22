"""Provedor `falso` da IA (A4, Senpai_Mobile_Android#3; ADR 0013): respostas fixas, sem rede e sem custo.

Serve aos testes, ao CI e ao teste de ponta a ponta do app. A ficha usa os primeiros exercícios do catálogo que não
citam uma região sensível do perfil; a leitura devolve linhas a partir do catálogo, com confiança baixa, para exercitar
a tela de revisão do app. Um pedido com `#falhar` responde fora do esquema (`ia-resposta-invalida`).
"""

from __future__ import annotations

from typing import Any

from senpai_backend.preparacao.ia.esquemas import ItemCatalogo, PedidoFicha

FALHAR = "#falhar"
ITENS_FICHA = 4
ITENS_LEITURA = 3
_OBJETIVO = {"pliometria": "velocidade", "condicionamento": "resistencia", "mobilidadePrevencao": "prevencao"}
_ALVO = {"repeticoes": 10, "tempo": 30, "distancia": 20}


def _cita(item: ItemCatalogo, regioes: list[str]) -> bool:
    texto = " ".join([item.nome, *item.sinonimos]).lower()
    return any(regiao.lower() in texto for regiao in regioes)


class ProvedorFalso:
    def gerar_ficha(self, pedido: PedidoFicha) -> object:
        if FALHAR in pedido.pedido:
            return {"itens": "fora do esquema"}
        escolhidos = [i for i in pedido.catalogo if not _cita(i, pedido.perfil.regioes_sensiveis)][:ITENS_FICHA]
        itens: list[dict[str, Any]] = [
            {
                "exercicio_id": item.id,
                "objetivo": _OBJETIVO.get(item.categoria, "forca"),
                "series": 3,
                "alvo": _ALVO.get(item.medida, 10),
                "descanso_s": 60,
            }
            for item in escolhidos
        ]
        return {
            "nome": "Ficha de teste",
            "explicacao": "Ficha montada pelo provedor falso, sem IA, para testar o fluxo.",
            "avisos": ["Ficha de teste (provedor falso)."],
            "itens": itens,
        }

    def ler_ficha(self, foto: bytes, tipo_midia: str, catalogo: list[ItemCatalogo]) -> object:
        itens = [
            {
                "texto_original": f"{item.nome} 3x10",
                "nome_lido": item.nome,
                "exercicio_id": item.id,
                "series": 3,
                "alvo": 10,
                "confianca": 0.5,
            }
            for item in catalogo[:ITENS_LEITURA]
        ]
        return {"titulo": "Ficha lida (teste)", "itens": itens, "ignoradas": [], "varias_fichas": False}
