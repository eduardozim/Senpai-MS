"""As 14 modalidades de treino do legado (training_analyzer.py:44-205, training_feedback.py:30-36).

Só os campos usados no cálculo e na identificação: chave, nome, se é solo ou em dupla e a
faixa de cadência esperada (golpes por minuto). Descrições, focos e textos pedagógicos ficam
para a etapa do diagnóstico.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, FrozenSet, Tuple


@dataclass(frozen=True)
class Modality:
    key: str
    name: str
    solo_or_pair: str                      # "solo", "pair" ou "solo_or_pair"
    expected_cadence_cpm: Tuple[int, int]


MODALITIES: Dict[str, Modality] = {
    m.key: m
    for m in (
        Modality("ashi_sabaki", "Ashi-sabaki (足捌き)", "solo_or_pair", (30, 90)),
        Modality("suburi", "Suburi (素振り)", "solo", (25, 60)),
        Modality("kihon", "Kihon (基本)", "solo_or_pair", (10, 30)),
        Modality("kirikaeshi", "Kirikaeshi (切り返し)", "pair", (45, 90)),
        Modality("uchikomi_geiko", "Uchikomi-geiko (打込稽古)", "pair", (20, 50)),
        Modality("kakari_geiko", "Kakari-geiko (掛稽古)", "pair", (35, 75)),
        Modality("yakusoku_geiko", "Yakusoku-geiko (約束稽古)", "pair", (12, 35)),
        Modality("waza_geiko", "Waza-geiko (技稽古)", "pair", (12, 35)),
        Modality("oji_waza", "Oji-waza (応じ技)", "pair", (10, 30)),
        Modality("ji_geiko", "Ji-geiko (地稽古)", "pair", (8, 25)),
        Modality("shiai_geiko", "Shiai-geiko (試合稽古)", "pair", (6, 20)),
        Modality("nihon_kendo_kata", "Nihon Kendō Kata (日本剣道形)", "pair", (4, 15)),
        Modality(
            "bokuto_kihon_waza",
            "Bokutō ni yoru Kendō Kihon Waza Keiko Hō (木刀による剣道基本技稽古法)",
            "pair",
            (6, 20),
        ),
        Modality("shinsa", "Shinsa (審査)", "pair", (6, 22)),
    )
}

# Modalidades com fumikomi: só nelas o Ki-Ken-Tai-Ichi (pé x espada) é medido.
FUMIKOMI_MODALITIES: FrozenSet[str] = frozenset({
    "kihon", "kirikaeshi", "uchikomi_geiko", "kakari_geiko", "yakusoku_geiko", "waza_geiko",
    "oji_waza", "ji_geiko", "shiai_geiko", "shinsa",
})
# O Ki-Ken-Tai-Ichi só entra na nota quando foi medido nesta fração das repetições (mínimo 2).
KIKENTAI_MIN_MEASURED_FRACTION = 0.3

# Faixa usada pelo legado quando a modalidade não está na tabela.
DEFAULT_CADENCE_RANGE: Tuple[int, int] = (20, 60)
