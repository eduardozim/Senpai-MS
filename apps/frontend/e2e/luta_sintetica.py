"""Luta sintética em `pose.v1` (NDJSON na saída padrão) para o E2E da análise fundida (F08-05b, #221; decisão E1).

Usa a mesma cena dos testes do ai-engine (`services/ai-engine/tests/match_scene.py`): dois lutadores com golpes, sem
pessoa real. Para a API aceitar os pontos ligados a um vídeo enviado, cada quadro leva o SHA-256 dos pesos aprovados
(o do modelo do sistema) e as dimensões do vídeo. Os pontos não mudam: é a mesma luta em todos os ângulos.

Uso: python -I luta_sintetica.py --pesos <sha256> --largura 320 --altura 240 [--semente 1]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_CENAS = Path(__file__).resolve().parents[3] / "services" / "ai-engine" / "tests"
sys.path.insert(0, str(_CENAS))

import match_scene


def main() -> None:
    argumentos = argparse.ArgumentParser(description=__doc__)
    argumentos.add_argument("--pesos", required=True)
    argumentos.add_argument("--largura", type=int, required=True)
    argumentos.add_argument("--altura", type=int, required=True)
    argumentos.add_argument("--semente", type=int, default=1)
    opcoes = argumentos.parse_args()
    cena = match_scene.random_scene(opcoes.semente, complete=True)
    saida = sys.stdout
    for quadro in cena.frames:
        dados = quadro.to_dict()
        dados["source_id"] = "luta-sintetica"
        dados["model"]["weights_sha256"] = opcoes.pesos
        dados["image"] = {"width": opcoes.largura, "height": opcoes.altura}
        saida.write(json.dumps(dados) + "\n")


if __name__ == "__main__":
    main()
