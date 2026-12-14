"""Importador do legado, sem banco: conversões, divisão, remontagem, privacidade e colunas tipadas (F05-04, #94)."""

from __future__ import annotations

import copy
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import legado_sintetico as ls
import pytest

from senpai_backend.legado import conversao as cv
from senpai_backend.legado import fontes, tipadas
from senpai_backend.legado.privacidade import has_personal_data
from senpai_backend.models.legado import UNKNOWN_LICENSE

# --- Conversões --------------------------------------------------------------------------------------------------


def test_naive_dates_are_sao_paulo() -> None:
    value = cv.instante("campo", "2026-12-14T10:00:00")
    assert value is not None
    assert value.utcoffset() == timedelta(hours=-3)
    assert value.astimezone(UTC) == datetime(2026, 12, 14, 13, 0, tzinfo=UTC)


def test_sao_paulo_daylight_saving_in_the_past() -> None:
    # Em dezembro de 2018 ainda havia horário de verão em São Paulo (-02:00).
    value = cv.instante("campo", "2018-12-01T10:00:00")
    assert value is not None
    assert value.utcoffset() == timedelta(hours=-2)


def test_dates_with_zone_are_kept() -> None:
    utc = cv.instante("campo", "2026-01-11T10:00:00Z")
    offset = cv.instante("campo", "2026-01-11T10:00:00+05:30")
    assert utc == datetime(2026, 1, 11, 10, 0, tzinfo=UTC)
    assert offset is not None and offset.utcoffset() == timedelta(hours=5, minutes=30)


def test_compact_stamp_is_sao_paulo() -> None:
    value = cv.instante("treinado_em", "20260110T100000")
    assert value is not None
    assert value.astimezone(UTC) == datetime(2026, 1, 10, 13, 0, tzinfo=UTC)


def test_video_time_in_milliseconds() -> None:
    assert cv.instante_video_ms("timestamp", "01:02.345") == 62_345
    assert cv.instante_video_ms("timestamp", "120:00.000") == 7_200_000
    assert cv.instante_video_ms("timestamp", None) is None


@pytest.mark.parametrize(
    ("func", "valor", "trecho"),
    [
        (cv.instante, ls.SECRET, "data em formato não reconhecido"),
        (cv.instante, 20260110, "data não é texto"),
        (cv.instante_video_ms, f"1:{ls.SECRET}", "fora do formato MM:SS.mmm"),
        (cv.instante_video_ms, "01:60.000", "fora do formato MM:SS.mmm"),
        (cv.instante_video_ms, 62.3, "fora do formato MM:SS.mmm"),
        (cv.decimal, ls.SECRET, "não é número"),
        (cv.decimal, True, "não é número"),
        (cv.inteiro, 3.0, "não é inteiro"),
        (cv.inteiro, False, "não é inteiro"),
        (cv.booleano, "sim", "não é booleano"),
        (cv.texto, 3, "não é texto"),
        (cv.texto_obrigatorio, "", "ausente ou vazio"),
        (cv.texto_obrigatorio, None, "ausente ou vazio"),
    ],
)
def test_conversion_errors_never_show_the_value(func: Any, valor: Any, trecho: str) -> None:
    with pytest.raises(cv.ConversaoError, match=trecho) as info:
        func("campo_x", valor)
    assert str(info.value).startswith("campo_x: ")
    assert ls.SECRET not in str(info.value)


def test_scalar_conversions() -> None:
    assert cv.decimal("c", 0.1) == Decimal("0.1")
    assert cv.decimal("c", 3) == Decimal(3)
    assert cv.decimal("c", None) is None
    assert cv.inteiro("c", 4) == 4
    assert cv.inteiro("c", None) is None
    assert cv.booleano("c", False) is False
    assert cv.booleano("c", None) is None
    assert cv.texto("c", "a") == "a"
    assert cv.texto_obrigatorio("c", "a") == "a"


# --- Privacidade (J5) --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("conteudo", "posicao", "esperado"),
    [
        ({"id": "x", "strike_type": "men"}, "/0", False),
        ({"notes": "algo"}, "/0", True),
        ({"notes": ""}, "/0", False),
        ({"kenshi": None, "aka": []}, "/0", False),
        ({"nivel": [{"x": {"reviewer_dan_name": "y"}}]}, "/0", True),
        ([{"url": "y"}], "$", True),
        ({"id": "x"}, "/rotulos/Vídeo de Fulano.mp4", True),
        ({"id": "x"}, "/AbCdEf12345", True),
        ({"id": "x"}, "/fontes/web_0123abcd", False),
        ({"id": "x"}, "/rotulos/campo_normal", False),
        ("texto", "$", False),
    ],
)
def test_personal_data_rule(conteudo: Any, posicao: str, esperado: bool) -> None:
    assert has_personal_data(conteudo, posicao) is esperado


# --- Divisão e remontagem (J1) -----------------------------------------------------------------------------------


def _roundtrip(plano: fontes.Plano, documento: Any) -> list[fontes.Registro]:
    registros = fontes.dividir("arquivo.json", plano, documento)
    partes = {r.posicao: copy.deepcopy(r.conteudo) for r in registros}
    assert fontes.canonical_sha256(fontes.remontar(plano, partes)) == fontes.canonical_sha256(documento)
    return registros


def test_pointer_escaping() -> None:
    assert fontes.pointer("a/b", "c~d", 3) == "/a~1b/c~0d/3"
    assert fontes._unpointer("/a~1b/c~0d/3") == ["a/b", "c~d", "3"]


def test_each_strategy_roundtrips() -> None:
    lista = _roundtrip(fontes.Plano("x", fontes.LISTA), [{"a": 1}, {"a": 1}, 3, None])
    assert [r.posicao for r in lista] == ["$", "/0", "/1", "/2", "/3"]
    assert lista[0].conteudo == []
    mapa = _roundtrip(fontes.Plano("x", fontes.MAPA), {"k/1": {"a": 1}, "k~2": {"b": 2}})
    assert [r.posicao for r in mapa] == ["$", "/k~11", "/k~02"]
    col_map = _roundtrip(fontes.Plano("x", fontes.COLECAO, chave="itens"), {"versao": 2, "itens": {"z": 1, "y": 2}})
    assert col_map[0].conteudo == {"versao": 2, "itens": {}}
    assert [r.posicao for r in col_map[1:]] == ["/itens/z", "/itens/y"]
    col_list = _roundtrip(fontes.Plano("x", fontes.COLECAO, chave="itens"), {"itens": list(range(12))})
    assert col_list[0].conteudo == {"itens": []}
    linhas = _roundtrip(fontes.Plano("x", fontes.LINHAS), [{"l": i} for i in range(11)])
    assert [r.posicao for r in linhas][:2] == ["/0", "/1"]
    documento = _roundtrip(fontes.Plano("x", fontes.DOCUMENTO), {"a": [1, 2]})
    assert [r.posicao for r in documento] == ["$"]
    assert _roundtrip(fontes.Plano("x", fontes.LISTA), []) and _roundtrip(fontes.Plano("x", fontes.LINHAS), []) == []


@pytest.mark.parametrize(
    ("plano", "documento", "trecho"),
    [
        (fontes.Plano("x", fontes.LISTA), {}, "deveria ser uma lista"),
        (fontes.Plano("x", fontes.MAPA), [], "deveria ser um objeto"),
        (fontes.Plano("x", fontes.COLECAO, chave="itens"), {"outra": []}, "falta a coleção itens"),
        (fontes.Plano("x", fontes.COLECAO, chave="itens"), {"itens": 3}, "falta a coleção itens"),
        (fontes.Plano("x", fontes.COLECAO, chave="itens"), [], "falta a coleção itens"),
    ],
)
def test_split_rejects_unexpected_shapes(plano: fontes.Plano, documento: Any, trecho: str) -> None:
    with pytest.raises(fontes.FonteError, match=trecho):
        fontes.dividir("arquivo.json", plano, documento)


def test_origin_and_license_by_plan_and_item(tmp_path: Path) -> None:
    lidos = {lido.arquivo: lido for lido in fontes.ler(ls.escrever(tmp_path))}
    catalogo = lidos["data/internet/catalogo.json"].registros
    assert {(r.origem, r.licenca, r.bloqueado_treino) for r in catalogo} == {("internet", UNKNOWN_LICENSE, True)}
    rotulos = {r.posicao: r for r in lidos["data/label_bank.json"].registros}
    assert rotulos["/rotulos/r2"].origem == "internet"
    assert rotulos[fontes.pointer("rotulos", ls.ROTULO_CHAVE_PESSOAL)].origem == "legado"
    assert rotulos["$"].origem == "legado" and rotulos["$"].licenca == fontes.LEGACY_LICENSE
    assert all(r.bloqueado_treino for lido in lidos.values() for r in lido.registros)
    # Só os itens das 5 famílias ganham colunas tipadas; o envelope não.
    assert rotulos["$"].familia is None and rotulos["/rotulos/r2"].familia == "rotulo"


def test_read_whole_tree(tmp_path: Path) -> None:
    lidos = fontes.ler(ls.escrever(tmp_path))
    assert len(lidos) == len(fontes.PLANOS)
    assert all(len(lido.sha256_bytes) == 64 for lido in lidos)
    cycles = next(lido for lido in lidos if lido.arquivo.endswith(".jsonl"))
    assert [r.conteudo for r in cycles.registros] == [{"ciclo": 1}, {"ciclo": 2}]


def test_coverage_errors(tmp_path: Path) -> None:
    docs = ls.documentos()
    ls.escrever(tmp_path, {**docs, "data/extra.json": {}})
    with pytest.raises(fontes.FonteError, match="fora da tabela de divisão: data/extra.json"):
        fontes.ler(tmp_path)
    (tmp_path / "data/extra.json").unlink()
    (tmp_path / "config/settings.json").unlink()
    with pytest.raises(fontes.FonteError, match="arquivo esperado ausente: config/settings.json"):
        fontes.ler(tmp_path)
    ls.escrever(tmp_path)
    (tmp_path / f"data/models/strike_filter/strike_filter_{ls.STAMP}.json").unlink()
    with pytest.raises(fontes.FonteError, match="ausente: data/models/strike_filter/strike_filter_"):
        fontes.ler(tmp_path)
    assert fontes.listar_arquivos(tmp_path / "nao-existe") == []


@pytest.mark.parametrize(
    ("conteudo", "trecho"),
    [
        (b'{"a": 1, "a": 2}', "chave repetida"),
        (b'{"a": NaN}', "valor NaN"),
        (b'{"a": ', "não é JSON válido"),
        (b"\xff\xfe", "não é JSON válido"),
    ],
)
def test_invalid_files(tmp_path: Path, conteudo: bytes, trecho: str) -> None:
    ls.escrever(tmp_path)
    (tmp_path / "config/settings.json").write_bytes(conteudo)
    with pytest.raises(fontes.FonteError, match=trecho):
        fontes.ler(tmp_path)


# --- Colunas tipadas (I2) ----------------------------------------------------------------------------------------


def test_typed_families() -> None:
    golpe = tipadas.revisao_golpe(ls.FEEDBACK)
    assert golpe["instante_video_ms"] == 62_345 and golpe["dan_revisor"] == 3 and golpe["nota_total"] == Decimal("0.5")
    assert golpe["revisado_em"].utcoffset() == timedelta(hours=-3)
    cur = tipadas.curadoria(ls.CURADORIA)
    assert cur["confianca"] is None and cur["curado_em"].utcoffset() == timedelta(0) and cur["clip_removido"] is True
    rot_b, rot_t = tipadas.rotulo(ls.ROTULO_BOOL), tipadas.rotulo(ls.ROTULO_TEXTO)
    assert (rot_b["valor_bool"], rot_b["valor_texto"]) == (True, None)
    assert (rot_t["valor_bool"], rot_t["valor_texto"]) == (None, "men")
    assert tipadas.rotulo({"id": "r"})["valor_bool"] is None
    otim = tipadas.otimizacao_perfil(ls.TREINO)
    assert otim["acuracia"] == Decimal("0.9") and otim["f1"] is None and otim["situacao"] == "ok"
    assert tipadas.otimizacao_perfil({"id": "t"})["situacao"] is None
    video = tipadas.video_internet(ls.CATALOGO)
    assert video["duracao_s"] == 100 and video["baixado_em"] is None
    # Nenhuma coluna tipada guarda dado pessoal.
    for colunas in (golpe, cur, rot_b, otim, video):
        assert ls.SECRET not in json.dumps(colunas, default=str)


@pytest.mark.parametrize(
    ("func", "item", "trecho"),
    [
        (tipadas.revisao_golpe, [], "item não é objeto"),
        (tipadas.revisao_golpe, {**ls.FEEDBACK, "id": None}, "id: ausente"),
        (tipadas.revisao_golpe, {**ls.FEEDBACK, "timestamp": "1.5"}, "timestamp: instante"),
        (tipadas.curadoria, {**ls.CURADORIA, "curator_dan": "4"}, "curator_dan: não é inteiro"),
        (tipadas.rotulo, {**ls.ROTULO_BOOL, "value": 1}, "value: não é booleano nem texto"),
        (tipadas.otimizacao_perfil, {**ls.TREINO, "optimization_summary": []}, "optimization_summary: não é objeto"),
        (tipadas.video_internet, {**ls.CATALOGO, "encontrado_em": "ontem"}, "encontrado_em: data"),
    ],
)
def test_typed_family_errors(func: Any, item: Any, trecho: str) -> None:
    with pytest.raises(cv.ConversaoError, match=trecho):
        func(item)
