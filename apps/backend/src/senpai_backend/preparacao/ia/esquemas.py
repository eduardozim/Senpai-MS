"""Contrato v1 entre o app SenpAI Mobile e a IA (A4, Senpai_Mobile_Android#3; ADR 0013).

Os mesmos campos e limites do app (`docs/preparacao-fisica/CONTRATO_SENPAI_MS.md` de lá, seções 5 e 6). O pedido não
aceita campo a mais (`extra="forbid"`): nada além do perfil de treino sem identificação chega à IA. A resposta da IA
passa por estes esquemas e depois pelo catálogo enviado (`validar_ficha`, `validar_leitura`); o app valida de novo.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

VERSAO = 1
PEDIDO_MAX = 500
CATALOGO_MAX = 400
ITENS_FICHA_MAX = 12
ITENS_LEITURA_MAX = 30
NOME_MAX = 80
SERIES = (1, 20)
ALVO = (1, 10_000)
DESCANSO_MAX_S = 1800
CARGA_MAX_KG = 1000.0

Curto = Annotated[str, Field(min_length=1, max_length=40)]
Dia = Annotated[int, Field(ge=1, le=7)]
Texto = Annotated[str, Field(max_length=300)]
Series = Annotated[int, Field(ge=SERIES[0], le=SERIES[1])]
Alvo = Annotated[int, Field(ge=ALVO[0], le=ALVO[1])]
Descanso = Annotated[int, Field(ge=0, le=DESCANSO_MAX_S)]
Carga = Annotated[float, Field(gt=0, le=CARGA_MAX_KG)]
Grupo = Annotated[int, Field(ge=1, le=ITENS_LEITURA_MAX)]
Objetivo = Literal["forca", "velocidade", "resistencia", "prevencao"]


class _Fechado(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ItemCatalogo(_Fechado):
    id: Annotated[str, Field(min_length=1, max_length=100)]
    nome: Annotated[str, Field(min_length=1, max_length=120)]
    sinonimos: Annotated[list[Annotated[str, Field(max_length=120)]], Field(max_length=20)] = []
    categoria: Curto
    medida: Curto
    unilateral: bool = False


Catalogo = Annotated[list[ItemCatalogo], Field(min_length=1, max_length=CATALOGO_MAX)]


class PerfilIa(_Fechado):
    """Perfil de treino sem identificação (D-029 do app)."""

    graduacao: Curto | None = None
    dias_keiko: Annotated[list[Dia], Field(max_length=7)] = []
    dias_keiko_forte: Annotated[list[Dia], Field(max_length=7)] = []
    dias_treino: Annotated[list[Dia], Field(max_length=7)] = []
    duracao_sessao_min: Annotated[int, Field(ge=15, le=180)] = 45
    equipamentos: Annotated[list[Curto], Field(max_length=30)] = []
    regioes_sensiveis: Annotated[list[Curto], Field(max_length=30)] = []
    restricoes: Annotated[str, Field(max_length=500)] | None = None
    dias_ate_shiai: Annotated[int, Field(ge=0, le=3650)] | None = None


class PedidoFicha(_Fechado):
    versao: Literal[1]
    pedido: Annotated[str, Field(max_length=PEDIDO_MAX)]
    foco: Curto | None = None
    perfil: PerfilIa
    catalogo: Catalogo


class PedidoLeitura(_Fechado):
    versao: Literal[1]
    foto_id: uuid.UUID
    catalogo: Catalogo


class ItemFicha(BaseModel):
    exercicio_id: Annotated[str, Field(min_length=1, max_length=100)]
    objetivo: Objetivo
    series: Series
    alvo: Alvo
    faixa_min: Alvo | None = None
    faixa_max: Alvo | None = None
    carga_kg: Carga | None = None
    descanso_s: Descanso | None = None
    grupo: Annotated[int, Field(ge=1, le=ITENS_FICHA_MAX)] | None = None


class RespostaFicha(BaseModel):
    nome: Annotated[str, Field(min_length=1, max_length=60)]
    explicacao: Annotated[str, Field(max_length=1000)] | None = None
    avisos: Annotated[list[Texto], Field(max_length=10)] = []
    itens: Annotated[list[ItemFicha], Field(min_length=1, max_length=ITENS_FICHA_MAX)]


class ItemLido(BaseModel):
    texto_original: Texto
    nome_lido: Annotated[str, Field(max_length=120)] | None = None
    exercicio_id: Annotated[str, Field(min_length=1, max_length=100)] | None = None
    series: Series | None = None
    alvo: Alvo | None = None
    faixa_min: Alvo | None = None
    faixa_max: Alvo | None = None
    carga_kg: Carga | None = None
    descanso_s: Descanso | None = None
    cada_lado: bool = False
    grupo: Grupo | None = None
    confianca: Annotated[float, Field(ge=0, le=1)] | None = None


class RespostaLeitura(BaseModel):
    titulo: Annotated[str, Field(max_length=NOME_MAX)] | None = None
    itens: Annotated[list[ItemLido], Field(max_length=ITENS_LEITURA_MAX)]
    ignoradas: Annotated[list[Texto], Field(max_length=50)] = []
    varias_fichas: bool = False


class RespostaInvalida(Exception):
    """A IA recusou o pedido ou respondeu fora do esquema ou do catálogo (definitivo: `ia-resposta-invalida`)."""


def _ids(catalogo: list[ItemCatalogo]) -> frozenset[str]:
    return frozenset(item.id for item in catalogo)


def validar_ficha(bruta: object, catalogo: list[ItemCatalogo]) -> RespostaFicha:
    """A resposta no esquema e só com exercícios do catálogo; item de fora sai, com aviso. Sem itens: inválida."""
    try:
        ficha = RespostaFicha.model_validate(bruta)
    except ValidationError:
        raise RespostaInvalida from None
    ids = _ids(catalogo)
    itens = [item for item in ficha.itens if item.exercicio_id in ids]
    if not itens:
        raise RespostaInvalida
    avisos = list(ficha.avisos)
    if len(itens) < len(ficha.itens) and len(avisos) < 10:
        avisos.append("Exercícios fora do catálogo foram retirados.")
    return ficha.model_copy(update={"itens": itens, "avisos": avisos})


def validar_leitura(bruta: object, catalogo: list[ItemCatalogo]) -> RespostaLeitura:
    """A resposta no esquema; um `exercicio_id` fora do catálogo vira nulo (a linha fica para o kendoca escolher)."""
    try:
        leitura = RespostaLeitura.model_validate(bruta)
    except ValidationError:
        raise RespostaInvalida from None
    ids = _ids(catalogo)
    itens = [
        i if i.exercicio_id is None or i.exercicio_id in ids else i.model_copy(update={"exercicio_id": None})
        for i in leitura.itens
    ]
    return leitura.model_copy(update={"itens": itens})
