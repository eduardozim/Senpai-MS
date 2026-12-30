"""Interrupções da imagem na análise da luta (#252; RC1 a RC3) e do treino (#272; TR1 a TR3).

Quando a câmera cai e volta, falta um trecho no meio dos quadros. O motor da análise mede o tempo pela posição do
quadro e por um fps só: sem tratar a falta, o fps médio cai, os instantes erram, e os quadros dos dois lados parecem
vizinhos.

Aqui, só para a análise, cada interrupção vira um trecho sem pose, no ritmo dos trechos com imagem. O rastreamento
acontece antes, só com os quadros recebidos, e não muda; o motor já trata posição sem pose como ausência. Nenhuma regra
muda, os pontos guardados não mudam, e uma transmissão sem interrupção passa igual.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from dataclasses import dataclass, replace
from statistics import median
from typing import TypeVar

from senpai_ai_engine.pipeline import TrackedVideo
from senpai_ai_engine.training import Segment, TrackedTraining

T = TypeVar("T")

# RC1: falta de quadros por mais de 1 s.
MINIMO_MS = 1_000.0
# Em ritmo muito baixo (menos de 3 quadros por segundo), 1 s entre quadros é o normal, e não uma interrupção.
VEZES_O_INTERVALO = 3.0
# O instante vem do cliente: um salto absurdo não pode encher a memória. Dá 1 h a 30 quadros por segundo.
VAZIOS_MAXIMOS = 108_000


@dataclass(frozen=True)
class Interrupcao:
    """Do último quadro antes da falta (`posicao`) ao primeiro depois dela."""

    posicao: int
    inicio_ms: float
    fim_ms: float
    vazios: int


def encontrar(instantes: Sequence[float]) -> tuple[Interrupcao, ...]:
    """As interrupções, em ordem; vazio quando não há nenhuma."""
    intervalos = [b - a for a, b in itertools.pairwise(instantes)]
    if not intervalos:
        return ()
    limite = max(MINIMO_MS, VEZES_O_INTERVALO * median(intervalos))
    normais = [d for d in intervalos if d <= limite]
    if len(normais) == len(intervalos) or sum(normais) <= 0:
        return ()
    passo = sum(normais) / len(normais)
    achadas = tuple(
        Interrupcao(i, instantes[i], instantes[i + 1], max(0, round(d / passo) - 1))
        for i, d in enumerate(intervalos)
        if d > limite
    )
    return achadas if sum(i.vazios for i in achadas) <= VAZIOS_MAXIMOS else ()


def abrir_instantes(instantes: Sequence[float], interrupcoes: Sequence[Interrupcao]) -> list[float]:
    """Os instantes com os das posições vazias, espaçados por igual dentro de cada interrupção."""
    saida: list[float] = []
    anterior = 0
    for i in interrupcoes:
        saida.extend(instantes[anterior : i.posicao + 1])
        passo = (i.fim_ms - i.inicio_ms) / (i.vazios + 1)
        saida.extend(i.inicio_ms + passo * n for n in range(1, i.vazios + 1))
        anterior = i.posicao + 1
    saida.extend(instantes[anterior:])
    return saida


def abrir(valores: Sequence[T], interrupcoes: Sequence[Interrupcao]) -> tuple[T | None, ...]:
    """Um valor por quadro, com as posições vazias em `None`."""
    return _abrir(valores, interrupcoes)


def abrir_rastreado(rastreado: TrackedVideo, interrupcoes: Sequence[Interrupcao]) -> TrackedVideo:
    """O rastreamento com as interrupções como posições sem pose de Aka nem de Shiro."""
    if not interrupcoes:
        return rastreado
    return replace(
        rastreado,
        # Repete o índice do último quadro recebido: nenhum quadro que não existe aparece no resultado.
        frame_indices=_abrir(rastreado.frame_indices, interrupcoes, repetir=True),
        timestamps_ms=tuple(abrir_instantes(rastreado.timestamps_ms, interrupcoes)),
        aka=_abrir(rastreado.aka, interrupcoes),
        shiro=_abrir(rastreado.shiro, interrupcoes),
    )


def nova_posicao(posicao: int, interrupcoes: Sequence[Interrupcao]) -> int:
    """Onde fica, com as interrupções abertas, o quadro recebido na posição `posicao`."""
    return posicao + sum(i.vazios for i in interrupcoes if i.posicao < posicao)


def lados(interrupcoes: Sequence[Interrupcao]) -> list[tuple[int, int]]:
    """De cada interrupção aberta, a posição do último quadro antes e a do primeiro depois."""
    return [(nova_posicao(i.posicao, interrupcoes), nova_posicao(i.posicao + 1, interrupcoes)) for i in interrupcoes]


def abrir_treino(rastreado: TrackedTraining, interrupcoes: Sequence[Interrupcao]) -> TrackedTraining:
    """O rastreamento do treino com as interrupções como posições sem ninguém."""
    if not interrupcoes:
        return rastreado
    return replace(
        rastreado,
        frame_indices=_abrir(rastreado.frame_indices, interrupcoes, repetir=True),
        timestamps_ms=tuple(abrir_instantes(rastreado.timestamps_ms, interrupcoes)),
        histories={k: _abrir(h, interrupcoes) for k, h in rastreado.histories.items()},
        summary=tuple(
            replace(
                s,
                first_frame=nova_posicao(s.first_frame, interrupcoes),
                last_frame=nova_posicao(s.last_frame, interrupcoes),
            )
            for s in rastreado.summary
        ),
        reassociations=tuple(
            replace(r, frame_index=nova_posicao(r.frame_index, interrupcoes)) for r in rastreado.reassociations
        ),
    )


def abrir_trecho(trecho: Segment, interrupcoes: Sequence[Interrupcao]) -> Segment:
    """O trecho começa e termina nos mesmos quadros recebidos."""
    return replace(
        trecho,
        start=nova_posicao(trecho.start, interrupcoes),
        end=nova_posicao(trecho.end - 1, interrupcoes) + 1,
    )


def _abrir(valores: Sequence[T], interrupcoes: Sequence[Interrupcao], repetir: bool = False) -> tuple[T, ...]:
    saida: list[T] = []
    anterior = 0
    for i in interrupcoes:
        saida.extend(valores[anterior : i.posicao + 1])
        saida.extend([valores[i.posicao] if repetir else None] * i.vazios)  # type: ignore[list-item]
        anterior = i.posicao + 1
    saida.extend(valores[anterior:])
    return tuple(saida)
