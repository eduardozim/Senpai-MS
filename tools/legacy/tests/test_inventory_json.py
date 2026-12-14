"""inventory_json.py: estrutura e contagens, sem valores, com JSON sintéticos (F05-01, #86)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import inventory_json as inv

SECRET = "Fulano de Tal Secreto"


def _write(root: Path, rel: str, data: object, jsonl: bool = False) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if jsonl:
        assert isinstance(data, list)
        path.write_text("\n".join(json.dumps(x) for x in data) + "\n", encoding="utf-8")
    else:
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def legacy(tmp_path: Path) -> Path:
    root = tmp_path / "legacy"
    _write(
        root,
        "data/feedback.json",
        [
            {"id": "a", "reviewer_dan_name": SECRET, "timestamp": "01:02.300", "created_at": "2026-12-01T10:00:00",
             "tempo_golpe_s": 1.5, "notes": None, "value": True},
            {"id": "a", "reviewer_dan_name": SECRET, "timestamp": "01:02.300", "created_at": "2026-12-01T10:00:00",
             "tempo_golpe_s": 1.5, "notes": None, "value": True},
            {"id": "b", "reviewer_dan_name": "", "timestamp": "", "created_at": "2026-12-01",
             "tempo_golpe_s": 2, "notes": "texto", "value": "sim"},
        ],
    )
    _write(root, "data/catalogo.json", {"MHsY73tzQXs": {"url": "https://exemplo"}, "AB": {"url": "x/y"}})
    _write(root, "data/rotulos.json", {"versao": 1, "rotulos": {f"video {SECRET}.mp4": {"kenshi": SECRET}}})
    _write(root, "data/fontes.json", {"sources": {f"web_{i:012x}": {"titulo": "t"} for i in range(3)}})
    _write(root, "data/models/m/modelo_20261201T091946.json", {"trained_at": "20261201T091946", "params": {}})
    _write(root, "data/models/m/modelo_20261202T091946.json", {"trained_at": "20261202T091946", "params": {}})
    _write(root, "data/ciclos.jsonl", [{"id": 1, "pasta": "C:\\x"}, {"id": 2, "pasta": "/tmp/y"}], jsonl=True)
    _write(root, "config/settings.json", {"processing_device": "cuda"})
    (root / "data" / "quebrado.json").write_text("{nao e json", encoding="utf-8")
    (root / "data" / "ignorado.txt").write_text(SECRET, encoding="utf-8")
    return root


def _report(root: Path) -> str:
    return inv.render(inv.inventory(root))


def test_output_never_contains_values(legacy: Path):
    text = _report(legacy)
    for value in (SECRET, "MHsY73tzQXs", "web_000000000001", "https://exemplo", "01:02.300", "2026-12-01", "C:\\x"):
        assert value not in text


def test_fields_types_nulls_formats_and_marks(legacy: Path):
    reports = {r.name: r for r in inv.inventory(legacy)}
    fb = reports["data/feedback.json"]
    assert fb.records == 3 and fb.duplicate_records == 1
    assert fb.fields["$[].notes"].nulls == 2
    assert fb.fields["$[].value"].types == {"booleano": 2, "texto": 1}
    assert fb.fields["$[].created_at"].formats == {"data e hora ISO": 2, "data ISO": 1}
    assert fb.fields["$[].timestamp"].formats == {"texto": 2, "vazio": 1}
    text = _report(legacy)
    assert "identificador: 2 distintos em 3, **1 repetidos**" in text
    assert "**pessoal: nome**" in text and "**texto livre: pode ter dado pessoal**" in text
    assert "| `$[].tempo_golpe_s` | decimal (2), inteiro (1) | 3 | 0 | — | s |" in text


def test_maps_hide_keys_and_report_shapes(legacy: Path):
    reports = {r.name: r for r in inv.inventory(legacy)}
    cat = reports["data/catalogo.json"]
    assert cat.records == 2 and "$.*.url" in cat.fields
    assert cat.maps["$"].shapes == {"ID de 11 caracteres (forma de ID do YouTube)": 1, "identificador em maiúsculas": 1}
    assert cat.fields["$.*.url"].formats == {"URL": 1, "caminho": 1}
    rot = reports["data/rotulos.json"]
    assert rot.maps["$.rotulos"].shapes == {"nome de arquivo de vídeo": 1}
    assert "**referência a praticante**" in _report(legacy)
    fontes = reports["data/fontes.json"]
    assert fontes.maps["$.sources"].shapes == {"ID gerado (prefixo e hexadecimal)": 3}


def test_families_jsonl_config_and_errors(legacy: Path):
    reports = {r.name: r for r in inv.inventory(legacy)}
    fam = reports["data/models/m/modelo_<instante>.json"]
    assert fam.files == 2
    assert fam.fields["$.trained_at"].formats == {"instante compacto (AAAAMMDDTHHMMSS)": 2}
    ciclos = reports["data/ciclos.jsonl"]
    assert ciclos.records == 2 and ciclos.fields["$[].pasta"].formats == {"caminho": 2}
    assert reports["config/settings.json"].records == 0
    assert reports["data/quebrado.json"].errors == ["JSONDecodeError em data/quebrado.json"]
    assert not any(name.endswith(".txt") for name in reports)


def test_key_shapes_and_large_maps():
    assert inv.key_shape("texto com espaço") == "texto com espaço ou acento"
    assert inv.key_shape("ação") == "texto com espaço ou acento"
    assert inv.key_shape("x-1") == "outro identificador"
    assert inv.string_format("12,5") == "número em texto"
    assert inv.is_map({f"campo_{i}": {} for i in range(inv.MAP_MIN_KEYS)})
    assert not inv.is_map({"a": {}, "b": 1})
    assert inv.records_of("texto") == []
    assert inv.records_of({"a": [1, 2], "b": {"Z": 1, "Y": 2, "X": 3}}) == [1, 2, 3]


def test_cli_refuses_output_inside_root_and_writes_crlf(legacy: Path, tmp_path: Path, capsys):
    assert inv.main(["--root", str(legacy), "--out", str(legacy / "dic.md")]) == 2
    assert "não pode ficar dentro" in capsys.readouterr().err
    assert not (legacy / "dic.md").exists()
    out = tmp_path / "dic.md"
    assert inv.main(["--root", str(legacy), "--out", str(out)]) == 0
    raw = out.read_bytes()
    assert raw.startswith(b"# F05") and b"\r\n" in raw and raw.count(b"\n") == raw.count(b"\r\n")
