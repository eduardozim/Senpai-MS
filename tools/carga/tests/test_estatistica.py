"""Estatística da ferramenta de carga (F06-08c, #128; W8): percentis, falhas, resumo e tabela."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import carga


def test_percentil_interpolacao_linear() -> None:
    valores = [40.0, 10.0, 30.0, 20.0]  # fora de ordem de propósito
    assert carga.percentil(valores, 0) == 10.0
    assert carga.percentil(valores, 100) == 40.0
    assert carga.percentil(valores, 50) == 25.0
    assert carga.percentil(valores, 95) == pytest.approx(38.5)
    assert carga.percentil([7.0], 99) == 7.0
    assert carga.percentil([], 50) is None
    for fora in (-1, 101):
        with pytest.raises(ValueError, match="fora de 0 a 100"):
            carga.percentil(valores, fora)


def test_falhou() -> None:
    assert carga.falhou({"status": 0})
    assert carga.falhou({"status": 429})
    assert carga.falhou({"status": 503})
    assert not carga.falhou({"status": 200})
    assert not carga.falhou({"status": 304})


def test_resumir() -> None:
    registros: list[dict[str, Any]] = [
        {"status": 200, "codigo": None, "ms": 10.0},
        {"status": 200, "codigo": None, "ms": 20.0},
        {"status": 429, "codigo": "fila-cheia", "ms": 5.0},
        {"status": 0, "codigo": "ConnectTimeout", "ms": 60000.0},
    ]
    resumo = carga.resumir(registros, duracao_s=2)
    assert resumo["n"] == 4 and resumo["rps"] == 2.0
    assert resumo["p50_ms"] == 15.0 and resumo["max_ms"] == 60000.0
    assert resumo["falhas"] == 2
    assert resumo["falhas_por_status"] == {"0 ConnectTimeout": 1, "429 fila-cheia": 1}
    vazio = carga.resumir([], duracao_s=1)
    assert (vazio["n"], vazio["p95_ms"], vazio["max_ms"], vazio["falhas"]) == (0, None, None, 0)
    with pytest.raises(ValueError, match="positiva"):
        carga.resumir(registros, duracao_s=0)


def test_agrupar_e_tabela() -> None:
    registros = [{"a": 1, "b": "x"}, {"a": 1, "b": "y"}, {"a": 2, "b": "x"}]
    grupos = carga.agrupar(registros, "a")
    assert {k: len(v) for k, v in grupos.items()} == {(1,): 2, (2,): 1}
    assert carga.tabela_md(("A", "B"), [(1, None)]) == "| A | B |\n| --- | --- |\n| 1 | — |"


def test_argumentos() -> None:
    args = carga.argumentos(["--saida", "x", "--emails", "y", "--niveis", "1,5", "--cenarios", "leitura,ws"])
    assert args.niveis == [1, 5] and args.cenarios == ["leitura", "ws"] and args.repeticoes == 3
    with pytest.raises(SystemExit):
        carga.argumentos(["--saida", "x", "--emails", "y", "--cenarios", "outro"])


def test_saida_nao_vazia(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "antigo.json").write_text("{}", encoding="utf-8")
    assert carga.main(["--saida", str(tmp_path), "--emails", str(tmp_path)]) == 2
    assert "use uma nova" in capsys.readouterr().err
