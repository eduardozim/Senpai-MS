"""Perfis de regras e linha de comando da F06-06 (#114; ponto 2 e decisão S2), contra o PostgreSQL.

- `perfis registrar`: os três perfis do legado viram a versão 1, com o aprovador indicado; repetir não muda nada.
- `trabalhador`: configuração exigida, `--uma-vez` e o laço com sinais. A execução das tarefas em si está em
  `test_api_analises`.
"""

from __future__ import annotations

import base64
import json
import os
import signal
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from analises_sinteticas import PERFIS_LEGADO
from sqlalchemy import Engine, make_url, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from senpai_backend import cli
from senpai_backend.analises import fila, perfis

pytestmark = pytest.mark.postgres

APROVADOR = "responsável pelo produto"


def _arquivo(tmp_path: Path, conteudo: str) -> Path:
    caminho = tmp_path / "perfis.json"
    caminho.write_text(conteudo, encoding="utf-8")
    return caminho


def test_ler_legado(tmp_path: Path) -> None:
    lidos = perfis.ler_legado(PERFIS_LEGADO)
    assert sorted(lidos) == ["normal", "permissivo", "rigido"]
    for regras in lidos.values():
        assert set(regras) <= set(perfis.CHAVES_DAS_REGRAS)  # sem descrição nem data de calibração

    normal = json.loads(PERFIS_LEGADO.read_text(encoding="utf-8"))["normal"]
    casos = {
        "{": "ilegível",
        "[]": "não tem perfis",
        "{}": "não tem perfis",
        '{"a": 1}': "fora do formato",
        json.dumps({"a": {**normal, "min_total_score": "alto"}}): "conferência",
    }
    for conteudo, mensagem in casos.items():
        with pytest.raises(perfis.PerfisError, match=mensagem):
            perfis.ler_legado(_arquivo(tmp_path, conteudo))
    with pytest.raises(perfis.PerfisError, match="ilegível"):
        perfis.ler_legado(tmp_path / "nao-existe.json")


def test_registrar(legado_engine: Engine) -> None:
    lidos = perfis.ler_legado(PERFIS_LEGADO)
    with pytest.raises(perfis.PerfisError, match="identificação"):
        perfis.registrar(legado_engine, lidos, "  ", date(2026, 12, 15))

    primeiro = perfis.registrar(legado_engine, lidos, APROVADOR, date(2026, 12, 15))
    assert [(r.nome, r.versao, r.situacao) for r in primeiro] == [(n, 1, "registrado") for n in lidos]
    segundo = perfis.registrar(legado_engine, lidos, "outra pessoa", date(2026, 12, 16))
    assert {r.situacao for r in segundo} == {"ja-registrado"}

    alterado = {**lidos, "normal": {**lidos["normal"], "min_total_score": 0.99}}
    with pytest.raises(perfis.PerfisError, match="outros parâmetros"):
        perfis.registrar(legado_engine, alterado, APROVADOR, date(2026, 12, 15))

    with Session(legado_engine) as db:
        normal = perfis.vigente(db, perfis.PADRAO)
        assert normal is not None and perfis.vigente(db, "outro") is None
        assert (normal.versao, normal.aprovador, normal.aprovado_em) == (1, APROVADOR, date(2026, 12, 15))
        versao = perfis.versao(normal)
        assert (versao.key, versao.version, versao.approved_at) == ("normal", 1, "2026-12-15")
        acoes = db.execute(text("SELECT acao, ator_id FROM app.auditoria")).all()
    assert acoes == [("perfil.registrado", None)] * 3


def test_cli_perfis(
    legado_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    registrar = ["perfis", "registrar", "--origem", str(PERFIS_LEGADO), "--aprovador", APROVADOR]
    assert cli.main([*registrar, "--data", "2026-12-15"]) == 0
    assert "normal: versão 1 (registrado)" in capsys.readouterr().out
    assert cli.main(registrar) == 0
    assert "normal: versão 1 (ja-registrado)" in capsys.readouterr().out

    assert cli.main(["perfis", "registrar", "--origem", str(_arquivo(tmp_path, "{")), "--aprovador", "x"]) == 2
    assert "recusado: arquivo ilegível" in capsys.readouterr().err
    assert cli.main(["perfis", "registrar", "--origem", str(PERFIS_LEGADO), "--aprovador", " "]) == 2
    assert "recusado:" in capsys.readouterr().err

    def falha(*_: Any) -> Any:
        raise OperationalError("x", {}, Exception())

    monkeypatch.setattr(perfis, "registrar", falha)
    assert cli.main(registrar) == 1
    assert "erro do banco (OperationalError)" in capsys.readouterr().err


@pytest.fixture
def ambiente(legado_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("SENPAI_CHAVE_SEGREDOS", base64.b64encode(os.urandom(32)).decode())
    monkeypatch.setenv("SENPAI_EMAIL_DIR", str(tmp_path / "emails"))
    monkeypatch.setenv("SENPAI_OBJETOS_DIR", str(tmp_path / "objetos"))
    return tmp_path


def test_cli_trabalhador_configuracao(
    ambiente: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("SENPAI_CHAVE_SEGREDOS", "nao-e-base64!")
    assert cli.main(["trabalhador", "--uma-vez"]) == 2
    assert "erro de configuração" in capsys.readouterr().err
    monkeypatch.delenv("SENPAI_CHAVE_SEGREDOS")
    assert cli.main(["trabalhador", "--uma-vez"]) == 2
    assert "precisa do banco, da identidade e da pasta dos objetos" in capsys.readouterr().err


def test_cli_trabalhador(ambiente: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["trabalhador", "--uma-vez"]) == 0
    assert "fila vazia" in capsys.readouterr().out

    monkeypatch.setattr(fila.Trabalhador, "executar_uma", lambda self: True)
    assert cli.main(["trabalhador", "--uma-vez"]) == 0
    assert "uma tarefa executada" in capsys.readouterr().out

    # Laço: os sinais param o trabalhador; os tratadores do processo do teste não mudam.
    tratadores: dict[int, Callable[..., None]] = {}
    monkeypatch.setattr(signal, "signal", lambda sinal, tratador: tratadores.__setitem__(sinal, tratador))

    def rodar(self: fila.Trabalhador, parar: Any, intervalo: float = 1.0) -> None:
        assert not parar.is_set()
        tratadores[signal.SIGTERM](signal.SIGTERM, None)
        assert parar.is_set()

    monkeypatch.setattr(fila.Trabalhador, "rodar", rodar)
    assert cli.main(["trabalhador"]) == 0
    saida = capsys.readouterr().out
    assert "trabalhador iniciado" in saida and "trabalhador parado" in saida
    assert set(tratadores) == {signal.SIGINT, signal.SIGTERM}
    senha = make_url(os.environ["SENPAI_DATABASE_URL"]).password
    assert senha and senha not in saida

    def falha(self: fila.Trabalhador) -> bool:
        raise OperationalError("x", {}, Exception())

    monkeypatch.setattr(fila.Trabalhador, "executar_uma", falha)
    assert cli.main(["trabalhador", "--uma-vez"]) == 1
    assert "erro do banco (OperationalError)" in capsys.readouterr().err
