"""Rollback de lote e conferência do legado no banco (F05-05, #96; decisões K1, K2 e K4).

Cada teste usa um banco novo, clonado de um modelo já migrado (I6), com o legado sintético.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import legado_sintetico as ls
import pytest
from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import OperationalError

from senpai_backend import cli
from senpai_backend.legado import conferencia, fontes, importador, rollback

pytestmark = pytest.mark.postgres

TYPED = ("revisao_golpe", "curadoria", "rotulo", "otimizacao_perfil", "video_internet")


def _count(conn: Connection, sql: str, **params: Any) -> int:
    return int(conn.execute(text(sql), params).scalar_one())


def _importar(engine: Engine, raiz: Path, docs: dict[str, Any] | None = None) -> importador.Resultado:
    return importador.importar(engine, fontes.ler(ls.escrever(raiz, docs)), "abc1234", dry_run=False)


def _changed_docs() -> dict[str, Any]:
    docs = ls.documentos()
    docs["data/feedback_dataset.json"] = [{**ls.FEEDBACK, "label": "verdadeiro_positivo"}]
    return docs


def test_rollback_removes_only_the_batch(legado_engine: Engine, tmp_path: Path) -> None:
    first = _importar(legado_engine, tmp_path / "v1")
    second = _importar(legado_engine, tmp_path / "v2", _changed_docs())
    assert second.total("importados") == 1

    resultado = rollback.reverter(legado_engine, first.lote_id, dry_run=False)
    assert (resultado.modo, resultado.registros) == ("real", first.total("importados"))
    assert resultado.tipadas == {t: (2 if t == "rotulo" else 1) for t in TYPED}

    with legado_engine.connect() as conn:
        assert _count(conn, "SELECT count(*) FROM legado.registro_legado") == 1
        assert _count(conn, "SELECT count(*) FROM legado.registro_legado WHERE lote_id = :l", l=second.lote_id) == 1
        assert _count(conn, "SELECT count(*) FROM legado.revisao_golpe") == 1
        assert sum(_count(conn, f"SELECT count(*) FROM legado.{t}") for t in TYPED) == 1
        situacoes = dict(conn.execute(text("SELECT id::text, situacao FROM legado.lote_importacao")).all())
        assert situacoes == {first.lote_id: "revertido", second.lote_id: "concluido"}
        acoes = [r[0] for r in conn.execute(text("SELECT acao FROM app.auditoria ORDER BY em, acao"))]
        assert sorted(acoes) == sorted([importador.AUDIT_ACTION] * 2 + [rollback.AUDIT_ACTION])

    # A conferência fecha depois do rollback: o lote revertido não tem linhas.
    conferido = conferencia.conferir(legado_engine)
    assert conferido.problemas == [] and conferido.registros == 1
    assert [(lote.situacao, lote.esperadas, lote.encontradas) for lote in conferido.lotes] == [
        ("revertido", 0, 0),
        ("concluido", 1, 1),
    ]

    # Importar de novo a versão original traz de volta o que o rollback apagou.
    again = _importar(legado_engine, tmp_path / "v3")
    assert (again.total("importados"), again.total("repetidos")) == (first.total("importados"), 0)
    assert conferencia.conferir(legado_engine).problemas == []


def test_rollback_keeps_rejections(legado_engine: Engine, tmp_path: Path) -> None:
    docs = ls.documentos()
    docs["data/feedback_dataset.json"] = [{**ls.FEEDBACK, "timestamp": "x"}]
    lote = _importar(legado_engine, tmp_path, docs)
    resultado = rollback.reverter(legado_engine, lote.lote_id, dry_run=False)
    assert resultado.rejeicoes_mantidas == 1
    with legado_engine.connect() as conn:
        assert _count(conn, "SELECT count(*) FROM legado.rejeicao_importacao") == 1


def test_rollback_dry_run_changes_nothing(legado_engine: Engine, tmp_path: Path) -> None:
    lote = _importar(legado_engine, tmp_path)
    resultado = rollback.reverter(legado_engine, lote.lote_id, dry_run=True)
    assert (resultado.modo, resultado.registros) == ("dry-run", lote.total("importados"))
    with legado_engine.connect() as conn:
        assert _count(conn, "SELECT count(*) FROM legado.registro_legado") == lote.total("importados")
        assert _count(conn, "SELECT count(*) FROM legado.lote_importacao WHERE situacao = 'concluido'") == 1
        assert _count(conn, "SELECT count(*) FROM app.auditoria") == 1


def test_rollback_refusals(legado_engine: Engine, tmp_path: Path) -> None:
    with pytest.raises(rollback.LoteRecusado, match="UUID"):
        rollback.reverter(legado_engine, "nao-e-uuid", dry_run=False)
    with pytest.raises(rollback.LoteRecusado, match="lote inexistente"):
        rollback.reverter(legado_engine, str(uuid.uuid4()), dry_run=False)

    lote = _importar(legado_engine, tmp_path)
    rollback.reverter(legado_engine, lote.lote_id, dry_run=False)
    with pytest.raises(rollback.LoteRecusado, match=r"\(este é real, revertido\)"):
        rollback.reverter(legado_engine, lote.lote_id, dry_run=False)

    with legado_engine.begin() as conn:
        failed = conn.execute(
            text(
                "INSERT INTO legado.lote_importacao (modo, commit_legado, sha256_arquivos, situacao) "
                "VALUES ('real', 'x', '{}'::jsonb, 'falhou') RETURNING id::text"
            )
        ).scalar_one()
    with pytest.raises(rollback.LoteRecusado, match=r"\(este é real, falhou\)"):
        rollback.reverter(legado_engine, failed, dry_run=False)


def test_rollback_check_failure_undoes_everything(
    legado_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lote = _importar(legado_engine, tmp_path)
    real_count = rollback._count_batch
    calls: list[int] = []

    def leaky(conn: Connection, lote_id: str) -> tuple[int, dict[str, int]]:
        calls.append(1)
        registros, tipadas = real_count(conn, lote_id)
        return (registros + 1, tipadas) if len(calls) == 2 else (registros, tipadas)

    monkeypatch.setattr(rollback, "_count_batch", leaky)
    with pytest.raises(rollback.RollbackError, match="não foi apagado por inteiro"):
        rollback.reverter(legado_engine, lote.lote_id, dry_run=False)
    with legado_engine.connect() as conn:
        assert _count(conn, "SELECT count(*) FROM legado.registro_legado") == lote.total("importados")
        assert _count(conn, "SELECT count(*) FROM legado.lote_importacao WHERE situacao = 'concluido'") == 1


def test_rollback_report(tmp_path: Path) -> None:
    resultado = rollback.ResultadoRollback("lote", "dry-run", 3, {"rotulo": 2}, 1)
    json_path, md_path = rollback.escrever(resultado, tmp_path)
    assert json_path.name.startswith("rollback_lote_") and json_path.name.endswith("_dry-run.json")
    dados = json.loads(json_path.read_text(encoding="utf-8"))
    assert dados["gravado"] is False and dados["registros_apagados"] == 3
    assert "| `rotulo` | 2 |" in md_path.read_text(encoding="utf-8")


# --- Conferência -------------------------------------------------------------------------------------------------


def test_conferencia_finds_tampering(legado_engine: Engine, tmp_path: Path) -> None:
    lote = _importar(legado_engine, tmp_path)
    assert conferencia.conferir(legado_engine).problemas == []
    with legado_engine.begin() as conn:
        # Adulteração de propósito: o trigger de imutabilidade é desligado só nesta transação de teste.
        conn.execute(text("ALTER TABLE legado.registro_legado DISABLE TRIGGER recusa_update_registro_legado"))
        conn.execute(text("UPDATE legado.registro_legado SET original = '{\"x\": 1}'::jsonb WHERE posicao = '/0'"))
        conn.execute(text("ALTER TABLE legado.registro_legado ENABLE TRIGGER recusa_update_registro_legado"))
        conn.execute(
            text("UPDATE legado.lote_importacao SET contagens = '{}'::jsonb WHERE id = :l"), {"l": lote.lote_id}
        )
    resultado = conferencia.conferir(legado_engine)
    tampered = _count_rows_at_zero(legado_engine)
    assert resultado.sha_divergentes == tampered
    assert resultado.problemas == [
        f"{tampered} registro(s) com SHA-256 que não confere com o original",
        f"lote {lote.lote_id}: {lote.total('importados')} linha(s), esperadas 0",
    ]
    json_path, md_path = conferencia.escrever(resultado, tmp_path / "rel")
    assert json.loads(json_path.read_text(encoding="utf-8"))["confere"] is False
    md = md_path.read_text(encoding="utf-8")
    assert "NÃO confere" in md and ls.SECRET not in md


def _count_rows_at_zero(engine: Engine) -> int:
    with engine.connect() as conn:
        return _count(conn, "SELECT count(*) FROM legado.registro_legado WHERE posicao = '/0'")


def test_conferencia_report_when_all_good(legado_engine: Engine, tmp_path: Path) -> None:
    _importar(legado_engine, tmp_path)
    _, md_path = conferencia.escrever(conferencia.conferir(legado_engine), tmp_path / "rel")
    assert "Nenhum." in md_path.read_text(encoding="utf-8")


# --- CLI ---------------------------------------------------------------------------------------------------------


def test_cli_reverter_lote(
    legado_engine: Engine, legado_repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lote = _importar(legado_engine, tmp_path / "src")
    out_dir = tmp_path / "rel"
    assert cli.main(["reverter-lote", lote.lote_id, "--relatorio", str(out_dir), "--dry-run"]) == 0
    assert "desfeito no fim (dry-run)" in capsys.readouterr().out
    assert cli.main(["reverter-lote", lote.lote_id, "--relatorio", str(out_dir)]) == 0
    assert "(gravado)" in capsys.readouterr().out
    assert len(list(out_dir.glob("rollback_lote_*.md"))) == 2

    assert cli.main(["reverter-lote", lote.lote_id, "--relatorio", str(out_dir)]) == 2
    assert capsys.readouterr().err.startswith("lote recusado: ")
    assert cli.main(["reverter-lote", lote.lote_id, "--relatorio", str(legado_repo / "rel")]) == 2
    assert "fora de qualquer repositório Git" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("erro", "trecho"),
    [
        (rollback.RollbackError("conferência: x"), "rollback desfeito: conferência: x"),
        (OperationalError("SELECT", {}, Exception(ls.SECRET)), "rollback desfeito: erro do banco (OperationalError)"),
    ],
)
def test_cli_reverter_lote_failures(
    legado_engine: Engine,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    erro: Exception,
    trecho: str,
) -> None:
    def fail(*args: Any, **kwargs: Any) -> Any:
        raise erro

    monkeypatch.setattr(rollback, "reverter", fail)
    assert cli.main(["reverter-lote", str(uuid.uuid4()), "--relatorio", str(tmp_path)]) == 1
    err = capsys.readouterr().err
    assert trecho in err and ls.SECRET not in err


def test_cli_conferir_legado(
    legado_engine: Engine,
    legado_repo: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lote = _importar(legado_engine, tmp_path / "src")
    out_dir = tmp_path / "rel"
    assert cli.main(["conferir-legado", "--relatorio", str(out_dir)]) == 0
    assert f"{lote.total('importados')} registros em 1 lotes: confere" in capsys.readouterr().out
    assert len(list(out_dir.glob("conferencia_legado_*_leitura.json"))) == 1

    assert cli.main(["conferir-legado", "--relatorio", str(legado_repo / "rel")]) == 2
    assert capsys.readouterr().err.startswith("relatório recusado: ")

    with legado_engine.begin() as conn:
        conn.execute(text("UPDATE legado.lote_importacao SET contagens = '{}'::jsonb"))
    assert cli.main(["conferir-legado", "--relatorio", str(out_dir)]) == 1
    assert "NÃO confere (1 problema(s))" in capsys.readouterr().out

    def fail(*args: Any, **kwargs: Any) -> Any:
        raise OperationalError("SELECT", {}, Exception(ls.SECRET))

    monkeypatch.setattr(conferencia, "conferir", fail)
    assert cli.main(["conferir-legado", "--relatorio", str(out_dir)]) == 1
    err = capsys.readouterr().err
    assert "erro do banco (OperationalError)" in err and ls.SECRET not in err
