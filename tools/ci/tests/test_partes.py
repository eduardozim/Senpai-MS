"""Divisão dos testes do CI (#326)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import partes


def test_cada_arquivo_do_backend_fica_em_uma_parte_so(capsys: pytest.CaptureFixture[str]) -> None:
    listados: list[str] = []
    for parte in range(1, 5):
        assert partes.main(["listar", str(parte), "4"]) == 0
        do_grupo = capsys.readouterr().out.split()
        assert do_grupo
        listados += do_grupo
    assert sorted(listados) == sorted(f"tests/{a.name}" for a in partes.TESTES.glob("test_*.py"))


def test_equilibra_pela_duracao_e_aceita_arquivo_novo() -> None:
    duracoes = {"a": 100.0, "b": 60.0, "c": 50.0}
    assert partes.dividir(["c", "novo", "b", "a"], duracoes, 2) == [["a", "novo"], ["b", "c"]]


def test_conferir_recusa_teste_a_menos(tmp_path: Path) -> None:
    for parte, testes in (("1", 3), ("2", 4)):
        (tmp_path / parte).mkdir()
        (tmp_path / parte / "junit.xml").write_text(f'<testsuites><testsuite tests="{testes}"/></testsuites>')
    assert partes.main(["conferir", str(tmp_path), "7"]) == 0
    assert partes.main(["conferir", str(tmp_path), "8"]) == 1
    assert partes.main(["conferir", str(tmp_path / "vazia"), "0"]) == 1


@pytest.mark.parametrize("argumentos", [[], ["listar", "5", "4"], ["listar", "0", "4"], ["outro", "1", "4"]])
def test_argumentos_errados(argumentos: list[str]) -> None:
    assert partes.main(argumentos) == 2
