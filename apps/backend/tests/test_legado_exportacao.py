"""Exportações iniciais do legado em JSON e CSV (F05-05, #96; decisão K5 e achado L8).

Cada teste usa um banco novo, clonado de um modelo já migrado (I6), com o legado sintético.
"""

from __future__ import annotations

import csv
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import legado_sintetico as ls
import pytest
from conftest import git
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError

from senpai_backend import cli
from senpai_backend.legado import exportacao, fontes, importador, rollback

pytestmark = pytest.mark.postgres

INSTANTE = datetime(2026, 12, 14, 21, 0, tzinfo=UTC)


def _importar(engine: Engine, raiz: Path, docs: dict[str, Any] | None = None) -> list[fontes.ArquivoLido]:
    lidos = fontes.ler(ls.escrever(raiz, docs))
    importador.importar(engine, lidos, "abc1234", dry_run=False)
    return lidos


def _csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_export_reproduces_the_source(legado_engine: Engine, tmp_path: Path) -> None:
    lidos = _importar(legado_engine, tmp_path / "src")
    resultado = exportacao.exportar(legado_engine, tmp_path / "out", lidos, "abc1234", agora=INSTANTE)
    manifesto = resultado.manifesto

    assert resultado.pasta.name == "exportacao_legado_20261214T210000Z"
    assert resultado.confere is True
    assert manifesto["comparacao_com_origem"] == {
        "commit_legado": "abc1234",
        "arquivos_na_origem": len(lidos),
        "arquivos_exportados": len(lidos),
        "iguais": len(lidos),
        "divergentes": [],
    }
    assert json.loads((resultado.pasta / "manifesto.json").read_text(encoding="utf-8")) == manifesto

    for lido in lidos:
        path = resultado.pasta / "json" / lido.arquivo
        entrada = next(e for e in manifesto["json"] if e["arquivo"] == lido.arquivo)
        assert entrada["registros"] == len(lido.registros)
        assert entrada["sha256_arquivo"] == hashlib.sha256(path.read_bytes()).hexdigest()
        if lido.arquivo.endswith(".jsonl"):
            exported = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        else:
            exported = json.loads(path.read_text(encoding="utf-8"))
        assert exported == lido.documento
    # O JSON é o legado como ele é, com os dados pessoais.
    feedback = (resultado.pasta / "json/data/feedback_dataset.json").read_text(encoding="utf-8")
    assert ls.SECRET in feedback


def test_csv_has_no_personal_values(legado_engine: Engine, tmp_path: Path) -> None:
    _importar(legado_engine, tmp_path / "src")
    resultado = exportacao.exportar(legado_engine, tmp_path / "out", agora=INSTANTE)
    assert resultado.confere is None and resultado.manifesto["comparacao_com_origem"] is None

    tabelas = {e["tabela"]: e for e in resultado.manifesto["csv"]}
    assert {t: e["linhas"] for t, e in tabelas.items()} == {
        "revisao_golpe": 1,
        "curadoria": 1,
        "rotulo": 2,
        "otimizacao_perfil": 1,
        "video_internet": 1,
    }
    for tabela, entrada in tabelas.items():
        path = resultado.pasta / "csv" / f"{tabela}.csv"
        raw = path.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf") and b"\r\n" in raw
        assert ls.SECRET.encode() not in raw
        assert "id_legado" not in entrada["colunas"] and "id_legado_sha256" in entrada["colunas"]
        assert entrada["sha256_arquivo"] == hashlib.sha256(raw).hexdigest()

    rotulos = {r["id_legado_sha256"]: r for r in _csv(resultado.pasta / "csv/rotulo.csv")}
    r1 = rotulos[hashlib.sha256(ls.ROTULO_BOOL["id"].encode()).hexdigest()]
    assert (r1["valor_bool"], r1["valor_texto"], r1["instante_s"]) == ("true", "", "1.5")
    revisao = _csv(resultado.pasta / "csv/revisao_golpe.csv")[0]
    assert datetime.fromisoformat(revisao["revisado_em"]) == datetime(2026, 1, 10, 13, 0, tzinfo=UTC)


def test_export_uses_latest_version_and_skips_reverted(legado_engine: Engine, tmp_path: Path) -> None:
    old = _importar(legado_engine, tmp_path / "v1")
    docs = ls.documentos()
    docs["data/feedback_dataset.json"] = [{**ls.FEEDBACK, "label": "verdadeiro_positivo"}]
    new = _importar(legado_engine, tmp_path / "v2", docs)

    latest = exportacao.exportar(legado_engine, tmp_path / "out", new, "v2", agora=INSTANTE)
    assert latest.confere is True
    against_old = exportacao.comparar(latest.manifesto["json"], old, "v1")
    assert against_old["divergentes"] == ["data/feedback_dataset.json"]
    assert against_old["iguais"] == len(old) - 1

    with legado_engine.connect() as conn:
        lotes = [str(r[0]) for r in conn.exec_driver_sql("SELECT id FROM legado.lote_importacao ORDER BY iniciado_em")]
    for lote in lotes:
        rollback.reverter(legado_engine, lote, dry_run=False)
    empty = exportacao.exportar(
        legado_engine, tmp_path / "out", old, "v1", agora=datetime(2026, 12, 14, 22, tzinfo=UTC)
    )
    comparacao = empty.manifesto["comparacao_com_origem"]
    assert empty.manifesto["json"] == [] and comparacao["iguais"] == 0
    assert len(comparacao["divergentes"]) == len(old) and empty.confere is False
    assert all(e["linhas"] == 0 for e in empty.manifesto["csv"])


def test_export_never_overwrites(legado_engine: Engine, tmp_path: Path) -> None:
    exportacao.exportar(legado_engine, tmp_path, agora=INSTANTE)
    with pytest.raises(exportacao.ExportacaoError, match="já existe"):
        exportacao.exportar(legado_engine, tmp_path, agora=INSTANTE)


# --- CLI ---------------------------------------------------------------------------------------------------------


def test_cli_exportar_legado(
    legado_engine: Engine, legado_repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fontes_repo = fontes.ler(legado_repo)
    importador.importar(legado_engine, fontes_repo, "abc1234", dry_run=False)
    out_dir = tmp_path / "out"

    assert cli.main(["exportar-legado", "--destino", str(out_dir)]) == 0
    assert f"exportados {len(fontes_repo)} documentos JSON e 5 tabelas CSV" in capsys.readouterr().out

    assert cli.main(["exportar-legado", "--destino", str(out_dir / "b"), "--origem", str(legado_repo)]) == 0
    assert f"{len(fontes_repo)} iguais, 0 divergentes" in capsys.readouterr().out

    # A origem mudou depois da importação (e foi commitada): a exportação não confere.
    (legado_repo / "config/settings.json").write_text('{"processing_device": "gpu"}', encoding="utf-8")
    git(legado_repo.parent, "commit", "-q", "-am", "muda")
    assert cli.main(["exportar-legado", "--destino", str(out_dir / "c"), "--origem", str(legado_repo)]) == 1
    assert ", 1 divergentes" in capsys.readouterr().out


def test_cli_exportar_legado_refusals(
    legado_engine: Engine, legado_repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["exportar-legado", "--destino", str(legado_repo / "out")]) == 2
    assert "fora de qualquer repositório Git" in capsys.readouterr().err
    (legado_repo / "config/settings.json").write_text("{}", encoding="utf-8")
    assert cli.main(["exportar-legado", "--destino", str(tmp_path / "out"), "--origem", str(legado_repo)]) == 2
    assert "não commitadas" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("erro", "trecho"),
    [
        (exportacao.ExportacaoError("a pasta já existe"), "exportação interrompida: a pasta já existe"),
        (OperationalError("SELECT", {}, Exception(ls.SECRET)), "erro do banco (OperationalError)"),
    ],
)
def test_cli_exportar_legado_failures(
    legado_engine: Engine,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    erro: Exception,
    trecho: str,
) -> None:
    def fail(*args: Any, **kwargs: Any) -> Any:
        raise erro

    monkeypatch.setattr(exportacao, "exportar", fail)
    assert cli.main(["exportar-legado", "--destino", str(tmp_path)]) == 1
    err = capsys.readouterr().err
    assert trecho in err and ls.SECRET not in err
