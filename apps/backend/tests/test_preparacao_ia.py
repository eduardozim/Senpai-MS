"""IA da preparação física sem banco: esquemas do contrato v1, provedor `falso` e configuração (A3 + A4,
Senpai_Mobile_Android#3; ADR 0013)."""

from __future__ import annotations

from typing import Any

import pytest

from senpai_backend.api.config import carregar
from senpai_backend.midia.servico import assinatura_confere
from senpai_backend.preparacao.ia import provedor
from senpai_backend.preparacao.ia.esquemas import (
    ItemCatalogo,
    PedidoFicha,
    RespostaInvalida,
    validar_ficha,
    validar_leitura,
)
from senpai_backend.preparacao.ia.falso import ProvedorFalso

CATALOGO = [
    ItemCatalogo(id="a", nome="Agachamento", categoria="membrosInferiores", medida="repeticoes"),
    ItemCatalogo(id="b", nome="Prancha", categoria="core", medida="tempo"),
]


def _item(exercicio: str, **extra: Any) -> dict[str, Any]:
    return {"exercicio_id": exercicio, "objetivo": "forca", "series": 3, "alvo": 8, **extra}


def test_ficha_so_com_o_catalogo() -> None:
    ficha = validar_ficha({"nome": "F", "itens": [_item("a"), _item("x")]}, CATALOGO)
    assert [i.exercicio_id for i in ficha.itens] == ["a"]
    assert ficha.avisos == ["Exercícios fora do catálogo foram retirados."]
    # Sem item de fora, sem aviso; com 10 avisos, não passa do limite.
    assert validar_ficha({"nome": "F", "itens": [_item("b")]}, CATALOGO).avisos == []
    cheia = validar_ficha({"nome": "F", "avisos": ["x"] * 10, "itens": [_item("a"), _item("x")]}, CATALOGO)
    assert len(cheia.avisos) == 10
    with pytest.raises(RespostaInvalida):
        validar_ficha({"nome": "F", "itens": [_item("x")]}, CATALOGO)
    for invalida in ({}, {"nome": "F", "itens": [_item("a", series=50)]}, {"nome": "F", "itens": [_item("a")] * 13}):
        with pytest.raises(RespostaInvalida):
            validar_ficha(invalida, CATALOGO)


def test_leitura_tira_o_que_nao_esta_no_catalogo() -> None:
    leitura = validar_leitura(
        {"itens": [{"texto_original": "Agach 3x8", "exercicio_id": "a"}, {"texto_original": "?", "exercicio_id": "x"}]},
        CATALOGO,
    )
    assert [i.exercicio_id for i in leitura.itens] == ["a", None]
    with pytest.raises(RespostaInvalida):
        validar_leitura({"itens": [{"texto_original": "x", "confianca": 2}]}, CATALOGO)


def test_provedor_falso() -> None:
    pedido = PedidoFicha.model_validate(
        {
            "versao": 1,
            "pedido": "#falhar",
            "perfil": {"regioes_sensiveis": ["prancha"]},
            "catalogo": [c.model_dump() for c in CATALOGO],
        }
    )
    with pytest.raises(RespostaInvalida):
        validar_ficha(ProvedorFalso().gerar_ficha(pedido), CATALOGO)
    ficha = validar_ficha(ProvedorFalso().gerar_ficha(pedido.model_copy(update={"pedido": "ok"})), CATALOGO)
    assert [i.exercicio_id for i in ficha.itens] == ["a"]  # a prancha cita a região sensível
    leitura = validar_leitura(ProvedorFalso().ler_ficha(b"\xff\xd8\xff", "image/jpeg", CATALOGO), CATALOGO)
    assert [i.exercicio_id for i in leitura.itens] == ["a", "b"]


def _com_sdk(monkeypatch: pytest.MonkeyPatch, presente: bool) -> None:
    """O SDK (extra [ia]) não está no ambiente de testes: simula o pacote instalado ou ausente."""
    monkeypatch.setattr(provedor.importlib.util, "find_spec", lambda nome: object() if presente else None)


def test_escolha_do_provedor(monkeypatch: pytest.MonkeyPatch) -> None:
    _com_sdk(monkeypatch, presente=True)
    assert provedor.nome(" ") is None and provedor.criar(None) is None
    assert isinstance(provedor.criar(provedor.nome("falso")), ProvedorFalso)
    assert provedor.nome("anthropic", "producao") == "anthropic"
    assert provedor.nome("falso", "desenvolvimento") == "falso"
    for valor in ("bedrock", "foundry", "openai"):
        with pytest.raises(ValueError, match="SENPAI_LLM_PROVEDOR"):
            provedor.nome(valor)
    # O falso não vale em produção (A4b); um ambiente desconhecido não sobe.
    with pytest.raises(ValueError, match="SENPAI_AMBIENTE=producao"):
        provedor.nome("falso", "producao")
    with pytest.raises(ValueError, match="SENPAI_AMBIENTE"):
        provedor.nome("", "prod")
    # Sem o SDK (extra [ia]), o anthropic não sobe.
    _com_sdk(monkeypatch, presente=False)
    with pytest.raises(ValueError, match=r"extra \[ia\]"):
        provedor.nome("anthropic")


def test_configuracao(monkeypatch: pytest.MonkeyPatch) -> None:
    _com_sdk(monkeypatch, presente=True)
    padrao = carregar({})
    assert (padrao.llm_provedor, padrao.foto_max_mb) == (None, 8)
    assert padrao.ia == provedor.ConfigIa("claude-opus-5-5", "medium", 30)
    lida = carregar(
        {
            "SENPAI_LLM_PROVEDOR": "anthropic",
            "SENPAI_AMBIENTE": "producao",
            "SENPAI_LLM_MODELO": "claude-sonnet-5-5",
            "SENPAI_LLM_ESFORCO": "low",
            "SENPAI_LLM_LIMITE_GLOBAL_DIA": "10000",
            "SENPAI_PREPARACAO_FOTO_MAX_MB": "20",
        }
    )
    assert (lida.llm_provedor, lida.foto_max_mb) == ("anthropic", 20)
    assert lida.ia == provedor.ConfigIa("claude-sonnet-5-5", "low", 10_000)
    for valor in ("0", "21", "x"):
        with pytest.raises(ValueError, match="SENPAI_PREPARACAO_FOTO_MAX_MB"):
            carregar({"SENPAI_PREPARACAO_FOTO_MAX_MB": valor})
    for nome, valor in (
        ("SENPAI_LLM_MODELO", "gpt-5"),
        ("SENPAI_LLM_MODELO", "claude-opus 5"),
        ("SENPAI_LLM_ESFORCO", "alto"),
        ("SENPAI_LLM_LIMITE_GLOBAL_DIA", "0"),
        ("SENPAI_LLM_LIMITE_GLOBAL_DIA", "10001"),
        ("SENPAI_LLM_LIMITE_GLOBAL_DIA", "x"),
    ):
        with pytest.raises(ValueError, match=nome):
            carregar({nome: valor})


def test_assinaturas_de_imagem() -> None:
    assert assinatura_confere("image/jpeg", b"\xff\xd8\xff\xe0" + bytes(8))
    assert assinatura_confere("image/png", b"\x89PNG\r\n\x1a\n" + bytes(4))
    assert assinatura_confere("image/webp", b"RIFF\x00\x00\x00\x00WEBP")
    assert not assinatura_confere("image/webp", b"RIFF\x00\x00\x00\x00AVI ")
    assert not assinatura_confere("image/png", b"\xff\xd8\xff\xe0" + bytes(8))
    assert not assinatura_confere("image/gif", b"GIF89a" + bytes(6))
