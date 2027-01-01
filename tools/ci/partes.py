"""Divide os testes do backend em partes para o CI e confere que nenhum ficou de fora (#326; CI1 e CI2).

- `partes.py listar 2 4`: os arquivos da parte 2 de 4, um por linha, a partir da pasta do backend.
- `partes.py conferir <pasta dos junit> <total>`: falha se as partes não somarem o total de testes coletados.

A divisão usa a duração medida de cada arquivo (`duracoes.json`, em segundos), só para equilibrar. Arquivo novo entra
sozinho, com `PADRAO_S`; não é preciso atualizar o JSON a cada teste.
"""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from collections.abc import Mapping, Sequence
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
TESTES = RAIZ / "apps" / "backend" / "tests"
DURACOES = Path(__file__).with_name("duracoes.json")
PADRAO_S = 20.0


def dividir(arquivos: Sequence[str], duracoes: Mapping[str, float], partes: int) -> list[list[str]]:
    """Do mais longo ao mais curto, cada arquivo vai para a parte mais vazia. A mesma entrada dá a mesma divisão."""
    grupos: list[list[str]] = [[] for _ in range(partes)]
    somas = [0.0] * partes
    for arquivo in sorted(arquivos, key=lambda a: (-duracoes.get(a, PADRAO_S), a)):
        menor = somas.index(min(somas))
        grupos[menor].append(arquivo)
        somas[menor] += duracoes.get(arquivo, PADRAO_S)
    return [sorted(grupo) for grupo in grupos]


def rodados(pasta: Path) -> int:
    """Quantos testes os relatórios JUnit das partes registram."""
    return sum(
        int(suite.attrib["tests"]) for arquivo in pasta.rglob("*.xml") for suite in ET.parse(arquivo).iter("testsuite")
    )


def main(argumentos: Sequence[str]) -> int:
    if len(argumentos) == 3 and argumentos[0] == "listar":
        parte, partes = int(argumentos[1]), int(argumentos[2])
        if not 1 <= parte <= partes:
            print(f"parte {parte} de {partes} não existe", file=sys.stderr)
            return 2
        duracoes = json.loads(DURACOES.read_text(encoding="utf-8"))
        arquivos = [a.relative_to(TESTES).as_posix() for a in TESTES.rglob("test_*.py")]
        print("\n".join(f"tests/{a}" for a in dividir(arquivos, duracoes, partes)[parte - 1]))
        return 0
    if len(argumentos) == 3 and argumentos[0] == "conferir":
        feitos, total = rodados(Path(argumentos[1])), int(argumentos[2])
        print(f"testes nas partes: {feitos}; coletados: {total}")
        return 0 if feitos == total > 0 else 1
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
