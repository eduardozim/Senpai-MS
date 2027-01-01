"""Filtro das sugestões de golpe, só no laboratório (F09, #334; LX3 e LX4).

As regras de Kendo sugerem golpes demais: nas 50 primeiras respostas, 43 não eram golpe. Aqui nada muda nelas. O filtro
só diz quais sugestões a pessoa vê primeiro: os dois lutadores perto, e as duas mãos rápidas ou os braços subindo. As
outras ficam guardadas.

Os limites saíram dessas mesmas respostas, que são poucas: não são uma medida de golpe, nem entram na análise das lutas.
"""

from __future__ import annotations

import warnings
from collections.abc import Sequence
from typing import Any

import numpy as np
from numpy.typing import NDArray
from senpai_schemas import PoseFrame

# Distância entre os troncos, em alturas do lutador.
PERTO = 0.85
# Velocidade da mão mais lenta das duas, em alturas por segundo, sem contar o movimento do tronco.
MAOS_RAPIDAS = 0.9
# Quanto as mãos sobem em relação aos ombros, em alturas.
BRACOS_SUBINDO = 0.25

_OMBROS, _PULSOS, _TRONCO = [5, 6], [9, 10], [5, 6, 11, 12]
_PONTOS = 17

Serie = NDArray[np.float64]


def _suave(serie: Serie, meia: int) -> Serie:
    """A mediana de cada ponto com os vizinhos: um salto de um quadro só não conta como movimento."""
    saida = np.full_like(serie, np.nan)
    for i in range(len(serie)):
        perto = serie[max(0, i - meia) : i + meia + 1]
        if np.isfinite(perto[:, 0]).sum() >= 3:
            saida[i] = np.nanmedian(perto, axis=0)
    return saida


class Corpos:
    """Os pontos e a altura dos dois lutadores em cada quadro, em pixels; vazio onde não foram vistos."""

    def __init__(self) -> None:
        self.instantes: list[float] = []
        self._pontos: tuple[list[Any], list[Any]] = ([], [])
        self._alturas: tuple[list[float], list[float]] = ([], [])

    def somar(self, quadros: Sequence[PoseFrame], trilha: Sequence[Sequence[int | None]]) -> None:
        for quadro, item in zip(quadros, trilha, strict=True):
            self.instantes.append(quadro.timestamp_ms)
            for k in (0, 1):
                pessoa = None if (indice := item[k]) is None else quadro.persons[indice]
                if pessoa is None:
                    self._pontos[k].append([(np.nan, np.nan)] * _PONTOS)
                    self._alturas[k].append(np.nan)
                else:
                    self._pontos[k].append([(p.x * quadro.width, p.y * quadro.height) for p in pessoa.keypoints])
                    self._alturas[k].append((pessoa.bbox[3] - pessoa.bbox[1]) * quadro.height)

    def provaveis(self, golpes: Sequence[tuple[float, int]]) -> list[bool]:
        """Para cada golpe (instante e lutador, 1 ou 2), se ele passa no filtro."""
        if len(self.instantes) < 2:
            return [False] * len(golpes)
        instantes = np.array(self.instantes)
        passo = float(np.median(np.diff(instantes)))
        pontos = [np.array(p, dtype=np.float64) for p in self._pontos]
        alturas = [np.array(a) for a in self._alturas]
        with warnings.catch_warnings():
            # Médias só de quadros vazios dão vazio, que é o que se quer.
            warnings.simplefilter("ignore", RuntimeWarning)
            return [
                self._provavel(int(np.abs(instantes - ms).argmin()), quem - 1, passo, pontos, alturas)
                for ms, quem in golpes
            ]

    @staticmethod
    def _provavel(i: int, quem: int, passo: float, pontos: list[Serie], alturas: list[Serie]) -> bool:
        def n(ms: float) -> int:
            return max(1, round(ms / passo))

        de, meia = max(0, i - n(1500)), n(67)
        c, fatia = i - de, slice(de, i + n(1500) + 1)
        altura = float(np.nanmedian(alturas[quem][max(0, i - n(500)) : i + n(500) + 1]))
        dele, outro = pontos[quem][fatia], pontos[1 - quem][fatia]
        tronco, tronco_do_outro = np.nanmean(dele[:, _TRONCO], axis=1), np.nanmean(outro[:, _TRONCO], axis=1)

        def maior(serie: Serie, antes: float, depois: float) -> float:
            janela = serie[max(0, c - n(antes)) : c + n(depois) + 1]
            return float(np.nanmax(janela)) if np.isfinite(janela).any() else float("nan")

        distancia = np.hypot(*(_suave(tronco, meia) - _suave(tronco_do_outro, meia)).T) / altura
        # Com o oponente encoberto, não se sabe a distância: a sugestão não é descartada por isso.
        if -maior(-distancia, 333, 500) > PERTO:
            return False

        salto = n(100)
        velocidades = []
        for pulso in _PULSOS:
            mao = _suave(dele[:, pulso] - tronco, meia)
            velocidades.append(np.hypot(*(mao[salto:] - mao[:-salto]).T) / altura / (salto * passo / 1000))
        if maior(np.minimum(*velocidades), 333, 233) >= MAOS_RAPIDAS:
            return True

        maos, ombros = _suave(dele[:, _PULSOS].mean(axis=1), meia), _suave(dele[:, _OMBROS].mean(axis=1), meia)
        acima = (ombros[:, 1] - maos[:, 1]) / altura
        return maior(acima, 667, 300) + maior(-acima, 1167, 300) >= BRACOS_SUBINDO
