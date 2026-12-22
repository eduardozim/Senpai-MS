"""Provedor `anthropic` da IA da preparação física, com um cliente substituto: sem rede e sem custo (A4b,
Senpai_Mobile_Android#4; ADR 0013).

As exceções são as do SDK, construídas com respostas HTTP sintéticas. O teste com a API real fica fora daqui: ele
gasta dinheiro e só roda com aprovação (medição de custo da A4b).
"""

from __future__ import annotations

import base64
import json
import logging
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any, get_args

import anthropic
import httpx2
import pytest

from senpai_backend.preparacao.ia import provedor
from senpai_backend.preparacao.ia.esquemas import (
    ItemCatalogo,
    ItemFicha,
    ItemLido,
    PedidoFicha,
    RespostaFicha,
    RespostaInvalida,
    RespostaLeitura,
    validar_ficha,
    validar_leitura,
)
from senpai_backend.preparacao.ia.provedor import ConfigIa, ProvedorIndisponivel
from senpai_backend.preparacao.ia.provedor_anthropic import (
    BETA_FALLBACK,
    ESQUEMA_FICHA,
    ESQUEMA_LEITURA,
    SISTEMA_FICHA,
    SISTEMA_LEITURA,
    TEMPO_LIMITE_S,
    ProvedorAnthropic,
    catalogo_json,
)

CATALOGO = [
    ItemCatalogo(id="cat-agachamento", nome="Agachamento", categoria="membrosInferiores", medida="repeticoes"),
    ItemCatalogo(id="cat-prancha", nome="Prancha", sinonimos=["plank"], categoria="core", medida="tempo"),
]
PEDIDO = PedidoFicha.model_validate(
    {
        "versao": 1,
        "pedido": "Quero mais explosão no fumikomi",
        "foco": "explosao",
        "perfil": {"regioes_sensiveis": ["joelho"], "dias_ate_shiai": 5},
        "catalogo": [c.model_dump() for c in CATALOGO],
    }
)
FICHA = {
    "nome": "Explosão",
    "explicacao": None,
    "avisos": ["Joelho poupado."],
    "itens": [
        {
            "exercicio_id": "cat-agachamento",
            "objetivo": "velocidade",
            "series": 3,
            "alvo": 8,
            "faixa_min": None,
            "faixa_max": None,
            "carga_kg": None,
            "descanso_s": 90,
            "grupo": None,
        },
        {
            "exercicio_id": "cat-inventado",
            "objetivo": "forca",
            "series": 3,
            "alvo": 10,
            "faixa_min": None,
            "faixa_max": None,
            "carga_kg": None,
            "descanso_s": None,
            "grupo": None,
        },
    ],
}
LEITURA = {
    "titulo": "Treino A",
    "itens": [
        {
            "texto_original": "Prancha 3x30s",
            "nome_lido": "Prancha",
            "exercicio_id": "cat-prancha",
            "series": 3,
            "alvo": 30,
            "faixa_min": None,
            "faixa_max": None,
            "carga_kg": None,
            "descanso_s": None,
            "cada_lado": False,
            "grupo": None,
            "confianca": 0.9,
        }
    ],
    "ignoradas": ["Data: 22/12"],
    "varias_fichas": False,
}
REQ = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def _mensagem(texto: str, parada: str = "end_turn", fallback: bool = False, uso: bool = True) -> SimpleNamespace:
    conteudo: list[SimpleNamespace] = [SimpleNamespace(type="thinking", thinking="")]
    if fallback:
        conteudo.append(SimpleNamespace(type="fallback"))
    conteudo.append(SimpleNamespace(type="text", text=texto))
    return SimpleNamespace(
        content=conteudo,
        stop_reason=parada,
        model="claude-opus-5-5",
        usage=SimpleNamespace(
            input_tokens=1200 if uso else None,
            output_tokens=800,
            cache_read_input_tokens=3000,
            cache_creation_input_tokens=None,
        ),
        _request_id="req_teste",
    )


class _Cliente:
    """Substituto do `anthropic.Anthropic`: guarda os argumentos e responde (ou levanta) o que o teste mandar."""

    def __init__(self, resposta: SimpleNamespace | Exception) -> None:
        self.chamadas: list[dict[str, Any]] = []
        self._resposta = resposta
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._criar))

    def _criar(self, **kwargs: Any) -> SimpleNamespace:
        self.chamadas.append(kwargs)
        if isinstance(self._resposta, Exception):
            raise self._resposta
        return self._resposta


def _provedor(resposta: SimpleNamespace | Exception, config: ConfigIa | None = None) -> tuple[ProvedorAnthropic, _Cliente]:
    cliente = _Cliente(resposta)
    tempos = iter([10.0, 12.5])
    return ProvedorAnthropic(cliente, config or ConfigIa(), lambda: next(tempos)), cliente


def _registros(caplog: pytest.LogCaptureFixture) -> list[dict[str, Any]]:
    return [json.loads(r.getMessage()) for r in caplog.records if r.name == "senpai.trabalhador.ia"]


def test_ficha_pedido_e_resposta(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="senpai.trabalhador.ia")
    ia, cliente = _provedor(_mensagem(json.dumps(FICHA)), ConfigIa(modelo="claude-sonnet-5-5", esforco="high"))
    bruta = ia.gerar_ficha(PEDIDO)
    ficha = validar_ficha(bruta, CATALOGO)
    assert [i.exercicio_id for i in ficha.itens] == ["cat-agachamento"]
    assert ficha.avisos[-1] == "Exercícios fora do catálogo foram retirados."

    [chamada] = cliente.chamadas
    assert chamada["model"] == "claude-sonnet-5-5"
    assert chamada["betas"] == [BETA_FALLBACK] and chamada["fallbacks"] == "default"
    assert chamada["output_config"] == {"effort": "high", "format": {"type": "json_schema", "schema": ESQUEMA_FICHA}}
    assert chamada["system"] == [{"type": "text", "text": SISTEMA_FICHA}]
    [mensagem] = chamada["messages"]
    catalogo, pedido = mensagem["content"]
    # O catálogo vem primeiro, em JSON canônico, e fecha o trecho que vai para o cache.
    assert catalogo["cache_control"] == {"type": "ephemeral"}
    assert catalogo["text"].endswith(catalogo_json(CATALOGO))
    assert "<pedido>\nQuero mais explosão no fumikomi\n</pedido>" in pedido["text"]
    assert '"dias_ate_shiai": 5' in pedido["text"] and "Foco: explosao" in pedido["text"]

    # O log tem tokens e tempo; nunca o pedido nem a resposta.
    [registro] = _registros(caplog)
    assert registro == {
        "evento": "ia-chamada",
        "tipo": "ia-ficha",
        "modelo": "claude-sonnet-5-5",
        "modelo_resposta": "claude-opus-5-5",
        "situacao": "end_turn",
        "duracao_ms": 2500,
        "fallback": False,
        "entrada": 1200,
        "saida": 800,
        "cache_lida": 3000,
        "cache_criada": 0,
        "request_id": "req_teste",
    }
    assert "fumikomi" not in caplog.text and "Explosão" not in caplog.text


def test_leitura_com_a_foto() -> None:
    ia, cliente = _provedor(_mensagem(json.dumps(LEITURA), uso=False))
    leitura = validar_leitura(ia.ler_ficha(b"\x89PNG\r\n\x1a\n", "image/png", CATALOGO), CATALOGO)
    assert [i.exercicio_id for i in leitura.itens] == ["cat-prancha"]
    [chamada] = cliente.chamadas
    assert chamada["system"][0]["text"] == SISTEMA_LEITURA
    assert chamada["output_config"]["format"]["schema"] == ESQUEMA_LEITURA
    assert chamada["output_config"]["effort"] == "medium"
    catalogo, imagem, pedido = chamada["messages"][0]["content"]
    assert catalogo["cache_control"] == {"type": "ephemeral"}
    assert imagem["source"] == {
        "type": "base64",
        "media_type": "image/png",
        "data": base64.standard_b64encode(b"\x89PNG\r\n\x1a\n").decode(),
    }
    assert pedido == {"type": "text", "text": "Leia a ficha desta foto."}


@pytest.mark.parametrize("parada", ["refusal", "max_tokens", "schema_enforcement_failed"])
def test_resposta_que_nao_serve_e_definitiva(parada: str, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="senpai.trabalhador.ia")
    ia, _ = _provedor(_mensagem("", parada, fallback=parada == "refusal"))
    with pytest.raises(RespostaInvalida):
        ia.gerar_ficha(PEDIDO)
    [registro] = _registros(caplog)
    assert (registro["situacao"], registro["fallback"]) == (parada, parada == "refusal")


def test_texto_que_nao_e_json() -> None:
    ia, _ = _provedor(_mensagem("não é JSON"))
    with pytest.raises(RespostaInvalida):
        ia.gerar_ficha(PEDIDO)


def test_tempo_esgotado_no_servidor_e_passageiro() -> None:
    ia, _ = _provedor(_mensagem("", "server_timeout"))
    with pytest.raises(ProvedorIndisponivel):
        ia.gerar_ficha(PEDIDO)


def _http(status: int) -> anthropic.APIStatusError:
    return anthropic.APIStatusError("erro", response=httpx2.Response(status, request=REQ), body=None)


@pytest.mark.parametrize(
    ("erro", "esperado", "situacao", "nivel", "configuracao"),
    [
        (lambda: anthropic.APIConnectionError(request=REQ), ProvedorIndisponivel, "sem-conexao", "INFO", False),
        (lambda: anthropic.APITimeoutError(request=REQ), ProvedorIndisponivel, "sem-conexao", "INFO", False),
        (lambda: _http(429), ProvedorIndisponivel, "http-429", "INFO", False),
        (lambda: _http(408), ProvedorIndisponivel, "http-408", "INFO", False),
        (lambda: _http(529), ProvedorIndisponivel, "http-529", "INFO", False),
        (lambda: _http(500), ProvedorIndisponivel, "http-500", "INFO", False),
        (lambda: _http(400), RespostaInvalida, "http-400", "ERROR", False),
        (lambda: _http(413), RespostaInvalida, "http-413", "ERROR", False),
        (lambda: _http(401), ProvedorIndisponivel, "http-401", "ERROR", True),
        (lambda: _http(404), ProvedorIndisponivel, "http-404", "ERROR", True),
    ],
)
def test_falhas_do_sdk(
    erro: Callable[[], Exception],
    esperado: type[Exception],
    situacao: str,
    nivel: str,
    configuracao: bool,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="senpai.trabalhador.ia")
    ia, _ = _provedor(erro())
    with pytest.raises(esperado):
        ia.ler_ficha(b"\xff\xd8\xff", "image/jpeg", CATALOGO)
    [record] = [r for r in caplog.records if r.name == "senpai.trabalhador.ia"]
    registro = json.loads(record.getMessage())
    assert (registro["tipo"], registro["situacao"], record.levelname) == ("ia-leitura", situacao, nivel)
    assert ("erro" in registro) is configuracao
    assert "entrada" not in registro


def _nulavel(propriedade: dict[str, Any]) -> bool:
    tipo = propriedade.get("type")
    return isinstance(tipo, list) and "null" in tipo


@pytest.mark.parametrize(
    ("esquema", "modelo", "item", "modelo_item"),
    [(ESQUEMA_FICHA, RespostaFicha, "itens", ItemFicha), (ESQUEMA_LEITURA, RespostaLeitura, "itens", ItemLido)],
)
def test_esquemas_espelham_o_contrato(
    esquema: dict[str, Any], modelo: type[Any], item: str, modelo_item: type[Any]
) -> None:
    """Os campos e a ordem dos modelos Pydantic, todos obrigatórios; dentro dos limites da saída estruturada."""
    interno = esquema["properties"][item]["items"]
    for obj, classe in ((esquema, modelo), (interno, modelo_item)):
        assert list(obj["properties"]) == list(classe.model_fields)
        assert obj["required"] == list(obj["properties"]) and obj["additionalProperties"] is False
        # Opcional no Pydantic = nulo no esquema.
        for nome, campo in classe.model_fields.items():
            nulo_no_modelo = type(None) in get_args(campo.annotation)
            assert _nulavel(obj["properties"][nome]) is nulo_no_modelo, nome
    unioes = sum(_nulavel(p) for p in (*esquema["properties"].values(), *interno["properties"].values()))
    assert unioes <= 16  # limite de parâmetros com união por pedido (modelos até o Claude 5.5)
    texto = json.dumps(esquema)
    for proibido in ("minimum", "maximum", "maxItems", "maxLength", "oneOf"):
        assert proibido not in texto


def test_cliente_do_ambiente(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "chave-de-teste")
    ia = provedor.criar("anthropic", ConfigIa(esforco="low"))
    assert isinstance(ia, ProvedorAnthropic)
    cliente = ia._cliente
    assert isinstance(cliente, anthropic.Anthropic)
    assert (cliente.max_retries, cliente.timeout) == (0, TEMPO_LIMITE_S)
    assert isinstance(provedor.criar("anthropic"), ProvedorAnthropic)
