"""Importador do legado contra o PostgreSQL (F05-04, #94): idempotência, dry-run, rejeições, falhas, relatório,
conferência da origem e CLI.

Cada teste usa um banco novo, clonado de um modelo já migrado (I6). Os dados são sintéticos (`legado_sintetico`),
exceto no teste marcado `legacy`, que lê o legado real só para leitura.
"""

from __future__ import annotations

import copy
import json
import os
import secrets
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import legado_sintetico as ls
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.exc import OperationalError

from senpai_backend import cli
from senpai_backend.db import DATABASE_URL_ENV, create_db_engine, database_url
from senpai_backend.legado import fontes, importador, origem, relatorio
from senpai_backend.models.dominio import LEGACY_DOJO_ID

pytestmark = pytest.mark.postgres

BACKEND_DIR = Path(__file__).resolve().parents[1]
LEGACY_DIR = BACKEND_DIR.parents[1] / "legacy" / "streamlit"
TYPED = ("revisao_golpe", "curadoria", "rotulo", "otimizacao_perfil", "video_internet")


@pytest.fixture(scope="module")
def template_db(temp_database: str) -> str:
    command.upgrade(Config(str(BACKEND_DIR / "alembic.ini")), "head")
    return temp_database


@pytest.fixture
def engine(template_db: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    """Banco novo para o teste, clonado do modelo migrado; a `SENPAI_DATABASE_URL` aponta para ele."""
    template_url = database_url()
    name = f"{template_db}_c{secrets.token_hex(3)}"
    admin = create_engine(template_url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}" TEMPLATE "{template_db}"'))
    monkeypatch.setenv(DATABASE_URL_ENV, template_url.set(database=name).render_as_string(hide_password=False))
    eng = create_db_engine()
    try:
        yield eng
    finally:
        eng.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        admin.dispose()


def _count(conn: Connection, table: str, where: str = "") -> int:
    return int(conn.execute(text(f"SELECT count(*) FROM {table} {where}")).scalar_one())


def _snapshot(engine: Engine) -> dict[str, int]:
    with engine.connect() as conn:
        tables = ["legado.registro_legado", "legado.lote_importacao", "legado.rejeicao_importacao", "app.auditoria"]
        return {t: _count(conn, t) for t in tables + [f"legado.{t}" for t in TYPED]}


def _ler(raiz: Path, docs: dict[str, Any] | None = None) -> list[fontes.ArquivoLido]:
    return fontes.ler(ls.escrever(raiz, docs))


# --- Importação --------------------------------------------------------------------------------------------------


def test_dry_run_leaves_nothing(engine: Engine, tmp_path: Path) -> None:
    lidos = _ler(tmp_path)
    resultado = importador.importar(engine, lidos, "abc1234", dry_run=True)
    assert resultado.modo == "dry-run"
    assert resultado.total("importados") == resultado.total("lidos") == sum(len(lido.registros) for lido in lidos)
    assert all(a.remontagem == importador.REMONTAGEM_OK for a in resultado.arquivos)
    assert set(_snapshot(engine).values()) == {0}


def test_real_import_then_second_run_imports_nothing(engine: Engine, tmp_path: Path) -> None:
    lidos = _ler(tmp_path)
    total = sum(len(lido.registros) for lido in lidos)

    first = importador.importar(engine, lidos, "abc1234", dry_run=False)
    assert (first.total("importados"), first.total("repetidos"), first.total("rejeitados")) == (total, 0, 0)
    assert all(a.reconciliado and a.remontagem == importador.REMONTAGEM_OK for a in first.arquivos)
    after_first = _snapshot(engine)
    assert after_first["legado.registro_legado"] == total
    assert {t: after_first[f"legado.{t}"] for t in TYPED} == {
        "revisao_golpe": 1,
        "curadoria": 1,
        "rotulo": 2,
        "otimizacao_perfil": 1,
        "video_internet": 1,
    }

    second = importador.importar(engine, lidos, "abc1234", dry_run=False)
    assert (second.total("importados"), second.total("repetidos")) == (0, total)
    after_second = _snapshot(engine)
    assert after_second["legado.registro_legado"] == total
    assert after_second["legado.lote_importacao"] == 2
    assert after_second["app.auditoria"] == 2

    with engine.connect() as conn:
        lote = conn.execute(
            text(
                "SELECT situacao, modo, commit_legado, contagens, sha256_arquivos FROM legado.lote_importacao WHERE id = :i"
            ),
            {"i": first.lote_id},
        ).one()
        assert lote.situacao == "concluido" and lote.modo == "real" and lote.commit_legado == "abc1234"
        assert lote.contagens["data/feedback_dataset.json"] == {
            "lidos": 2,
            "importados": 2,
            "repetidos": 0,
            "rejeitados": 0,
        }
        assert lote.sha256_arquivos == {lido.arquivo: lido.sha256_bytes for lido in lidos}
        assert (
            _count(conn, "legado.registro_legado", f"WHERE dojo_id <> '{LEGACY_DOJO_ID}' OR NOT bloqueado_treino") == 0
        )
        # Data sem fuso lida como America/Sao_Paulo (L4): 10h em São Paulo = 13h UTC.
        revisado = conn.execute(text("SELECT revisado_em AT TIME ZONE 'UTC' FROM legado.revisao_golpe")).scalar_one()
        assert revisado.isoformat() == "2026-01-10T13:00:00"
        pessoal = dict(
            conn.execute(
                text(
                    "SELECT posicao, dado_pessoal FROM legado.registro_legado WHERE arquivo = 'data/feedback_dataset.json'"
                )
            ).all()
        )
        assert pessoal == {"$": False, "/0": True}
        audit = conn.execute(text("SELECT acao, alvo_tipo, alvo_id::text FROM app.auditoria ORDER BY em LIMIT 1")).one()
        assert tuple(audit) == (importador.AUDIT_ACTION, "lote_importacao", first.lote_id)


def test_changed_item_becomes_new_version(engine: Engine, tmp_path: Path) -> None:
    importador.importar(engine, _ler(tmp_path), "v1", dry_run=False)
    docs = ls.documentos()
    docs["data/feedback_dataset.json"] = [{**ls.FEEDBACK, "label": "verdadeiro_positivo"}]
    resultado = importador.importar(engine, _ler(tmp_path, docs), "v2", dry_run=False)
    feedback = next(a for a in resultado.arquivos if a.arquivo == "data/feedback_dataset.json")
    assert (feedback.importados, feedback.repetidos) == (1, 1)
    assert resultado.total("importados") == 1
    with engine.connect() as conn:
        # A versão anterior continua: o legado não é sobrescrito.
        assert (
            _count(conn, "legado.registro_legado", "WHERE arquivo = 'data/feedback_dataset.json' AND posicao = '/0'")
            == 2
        )
        assert _count(conn, "legado.revisao_golpe") == 2


def test_rejections_are_recorded_without_values(engine: Engine, tmp_path: Path) -> None:
    docs = ls.documentos()
    docs["data/feedback_dataset.json"] = [{**ls.FEEDBACK, "timestamp": ls.SECRET}]
    docs["data/internet/catalogo.json"] = {ls.CATALOGO_ID: {**ls.CATALOGO, "consulta": "a\x00b"}}
    docs["data/label_bank.json"]["rotulos"][ls.ROTULO_CHAVE_PESSOAL] = {**ls.ROTULO_BOOL, "value": 1}
    resultado = importador.importar(engine, _ler(tmp_path, docs), "abc1234", dry_run=False)
    assert resultado.total("rejeitados") == 3
    por_arquivo = {a.arquivo: a for a in resultado.arquivos}
    for arquivo in ("data/feedback_dataset.json", "data/internet/catalogo.json", "data/label_bank.json"):
        assert por_arquivo[arquivo].rejeitados == 1
        assert por_arquivo[arquivo].reconciliado
        assert por_arquivo[arquivo].remontagem == importador.REMONTAGEM_NAO_VERIFICAVEL
    with engine.connect() as conn:
        assert _count(conn, "legado.rejeicao_importacao") == 3
        assert _count(conn, "legado.revisao_golpe") == 0

    json_path, md_path = relatorio.escrever(resultado, tmp_path / "relatorio")
    for path in (json_path, md_path):
        content = path.read_text(encoding="utf-8")
        assert ls.SECRET not in content
        assert ls.ROTULO_CHAVE_PESSOAL not in content
    dados = json.loads(json_path.read_text(encoding="utf-8"))
    assert dados["totais"]["rejeitados"] == 3 and dados["gravado"] is True
    assert {r["posicao_sha256"] for r in dados["rejeicoes"]} >= {relatorio.posicao_hash("/0")}
    assert "NÃO" not in md_path.read_text(encoding="utf-8")


def test_report_without_rejections(tmp_path: Path) -> None:
    resultado = importador.Resultado("lote", "dry-run", "abc", [importador.ContagemArquivo("a.json", "0" * 64, 1, 1)])
    _, md_path = relatorio.escrever(resultado, tmp_path)
    assert "Nenhuma." in md_path.read_text(encoding="utf-8")
    assert "desfeito no fim" in md_path.read_text(encoding="utf-8")


def test_empty_input(engine: Engine) -> None:
    resultado = importador.importar(engine, [], "abc1234", dry_run=True)
    assert resultado.arquivos == [] and resultado.total("lidos") == 0


# --- Falhas: tudo é desfeito -------------------------------------------------------------------------------------


def _expect_failure(engine: Engine, lidos: list[fontes.ArquivoLido], trecho: str, dry_run: bool = False) -> None:
    with pytest.raises(importador.ImportacaoError, match=trecho):
        importador.importar(engine, lidos, "abc1234", dry_run=dry_run)
    snap = _snapshot(engine)
    assert snap["legado.registro_legado"] == 0 and snap["app.auditoria"] == 0
    with engine.connect() as conn:
        lotes = conn.execute(text("SELECT situacao, contagens FROM legado.lote_importacao")).all()
    if dry_run:
        assert lotes == []
    else:
        assert [(s, c) for s, c in lotes] == [("falhou", {"erro": "ImportacaoError"})]


def test_failed_rebuild_rolls_back(engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(importador, "remontar", lambda plano, partes: {"diferente": True})
    _expect_failure(engine, _ler(tmp_path), "remontagem: o documento não confere")


def test_failed_dry_run_records_no_batch(engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(importador, "remontar", lambda plano, partes: {"diferente": True})
    _expect_failure(engine, _ler(tmp_path), "remontagem", dry_run=True)


def test_failed_hash_check_rolls_back(engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lidos = _ler(tmp_path)
    monkeypatch.setattr(importador, "canonical_sha256", lambda value: "f" * 64)
    _expect_failure(engine, lidos, "SHA-256 do original relido não confere")


def test_missing_rows_roll_back(engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(importador, "_STORED", importador._STORED + " LIMIT 1")
    _expect_failure(engine, _ler(tmp_path), "registros da origem ausentes")


def test_unreconciled_counts_roll_back(engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(importador.ContagemArquivo, "reconciliado", property(lambda self: False))
    _expect_failure(engine, _ler(tmp_path), "reconciliação: contagens não fecham")


def test_repeated_position_in_staging_rolls_back(engine: Engine, tmp_path: Path) -> None:
    lidos = _ler(tmp_path)
    lidos[0].registros.append(copy.copy(lidos[0].registros[0]))
    _expect_failure(engine, lidos, "staging: posição repetida")


# --- Origem (J6, J7) ---------------------------------------------------------------------------------------------


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=teste", "-c", "user.email=teste@example.invalid", "-C", str(cwd), *args],
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Repositório Git com o legado sintético em `legacy/`, tudo commitado."""
    raiz = tmp_path / "repo"
    legado = ls.escrever(raiz / "legacy")
    (raiz / ".gitignore").write_text("legacy/data/ignorado.json\n", encoding="utf-8")
    _git(raiz, "init", "-q")
    _git(raiz, "add", ".")
    _git(raiz, "commit", "-q", "-m", "legado sintético")
    return legado


def test_origin_accepts_committed_state(repo: Path, tmp_path: Path) -> None:
    fonte = origem.conferir(repo, tmp_path / "fora")
    assert len(fonte.commit) == 40 and fonte.caminho == repo.resolve()


@pytest.mark.parametrize(
    ("preparo", "trecho"),
    [
        (lambda legado: (legado / "config/settings.json").write_text("{}", encoding="utf-8"), "não commitadas"),
        (lambda legado: (legado / "data/novo.json").write_text("{}", encoding="utf-8"), "não commitadas"),
        (
            lambda legado: (legado / "data/ignorado.json").write_text("{}", encoding="utf-8"),
            r"1 arquivo\(s\) JSON fora do Git",
        ),
    ],
)
def test_origin_rejects_uncommitted_state(repo: Path, tmp_path: Path, preparo: Any, trecho: str) -> None:
    preparo(repo)
    with pytest.raises(origem.OrigemError, match=trecho):
        origem.conferir(repo, tmp_path / "fora")


def test_origin_rejects_bad_paths(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(origem.OrigemError, match="fora do repositório"):
        origem.conferir(repo, repo / "relatorios")
    with pytest.raises(origem.OrigemError, match="não é uma pasta"):
        origem.conferir(repo / "nao-existe", tmp_path / "fora")
    sem_git = tmp_path / "sem-git"
    sem_git.mkdir()
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    with pytest.raises(origem.OrigemError, match="git rev-parse falhou"):
        origem.conferir(sem_git, tmp_path / "fora")

    def no_git(*args: Any, **kwargs: Any) -> Any:
        raise FileNotFoundError

    monkeypatch.setattr(origem.subprocess, "run", no_git)
    with pytest.raises(origem.OrigemError, match="git não encontrado"):
        origem.conferir(repo, tmp_path / "fora")


# --- CLI ---------------------------------------------------------------------------------------------------------


def test_cli_dry_run_and_real(engine: Engine, repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out_dir = tmp_path / "relatorios"
    args = ["importar-legado", "--origem", str(repo), "--relatorio", str(out_dir)]
    assert cli.main([*args, "--dry-run"]) == 0
    assert "desfeito no fim (dry-run)" in capsys.readouterr().out
    assert _snapshot(engine)["legado.registro_legado"] == 0
    assert cli.main(args) == 0
    out = capsys.readouterr().out
    assert "(gravado)" in out and "0 rejeitados" in out
    assert len(list(out_dir.glob("*.md"))) == 2 and len(list(out_dir.glob("*.json"))) == 2
    assert ls.SECRET not in out


def test_cli_refuses_origin(engine: Engine, repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "config/settings.json").write_text("{}", encoding="utf-8")
    assert cli.main(["importar-legado", "--origem", str(repo), "--relatorio", str(tmp_path / "r")]) == 2
    assert capsys.readouterr().err.startswith("origem recusada: ")


@pytest.mark.parametrize(
    ("erro", "trecho"),
    [
        (importador.ImportacaoError("remontagem: x"), "importação desfeita: remontagem: x"),
        (OperationalError("SELECT", {}, Exception(ls.SECRET)), "importação desfeita: erro do banco (OperationalError)"),
    ],
)
def test_cli_import_failures(
    engine: Engine,
    repo: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    erro: Exception,
    trecho: str,
) -> None:
    def fail(*args: Any, **kwargs: Any) -> Any:
        raise erro

    monkeypatch.setattr(importador, "importar", fail)
    assert cli.main(["importar-legado", "--origem", str(repo), "--relatorio", str(tmp_path / "r")]) == 1
    err = capsys.readouterr().err
    assert trecho in err and ls.SECRET not in err


# --- Legado real (só leitura; fora do CI) ------------------------------------------------------------------------


@pytest.mark.legacy
def test_real_legacy_dry_run(engine: Engine) -> None:
    lidos = fontes.ler(LEGACY_DIR)
    resultado = importador.importar(engine, lidos, "legado-real", dry_run=True)
    assert len(lidos) == 39
    assert resultado.total("lidos") == resultado.total("importados") == 6255
    assert resultado.total("rejeitados") == 0
    assert all(a.reconciliado and a.remontagem == importador.REMONTAGEM_OK for a in resultado.arquivos)
    assert set(_snapshot(engine).values()) == {0}
    assert os.environ[DATABASE_URL_ENV].endswith(engine.url.database or "")
