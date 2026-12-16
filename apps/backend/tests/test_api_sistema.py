"""API: configuração, `/health` e `/ready` (F06-02, #106)."""

from __future__ import annotations

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from conftest import como_app
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

from senpai_backend.api.app import create_app, revisoes_esperadas
from senpai_backend.api.config import Configuracao, carregar
from senpai_backend.db import DATABASE_URL_ENV, DatabaseConfigError, database_url

SECRET = "S3nha-Que-Nao-Vaza"
# Porta 1: nada escuta nela, então a conexão é recusada na hora.
INALCANCAVEL = f"postgresql+psycopg://senpai:{SECRET}@127.0.0.1:1/senpai_db"


def test_carregar_sem_banco() -> None:
    assert carregar({}).database_url is None
    assert carregar({DATABASE_URL_ENV: "   "}).database_url is None


def test_carregar_com_banco() -> None:
    url = carregar({DATABASE_URL_ENV: INALCANCAVEL}).database_url
    assert url is not None and url.database == "senpai_db"


def test_carregar_url_invalida_impede_a_subida() -> None:
    with pytest.raises(DatabaseConfigError) as erro:
        carregar({DATABASE_URL_ENV: f"mysql://senpai:{SECRET}@x/y"})
    assert SECRET not in str(erro.value)


def test_create_app_le_o_ambiente(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(DATABASE_URL_ENV, raising=False)
    assert create_app().state.engine is None
    monkeypatch.setenv(DATABASE_URL_ENV, INALCANCAVEL)
    app = create_app()
    assert app.state.engine is not None
    app.state.engine.dispose()


def test_swagger_so_com_a_variavel() -> None:
    """F06-08a (#124; U5): o Swagger baixa o Swagger UI de um CDN; fica desligado fora do desenvolvimento."""
    assert carregar({}).docs is False
    assert carregar({"SENPAI_API_DOCS": "0"}).docs is False
    assert carregar({"SENPAI_API_DOCS": "1"}).docs is True
    with pytest.raises(ValueError, match="SENPAI_API_DOCS"):
        carregar({"SENPAI_API_DOCS": "sim"})
    with TestClient(create_app(Configuracao(database_url=None))) as client:
        assert client.get("/api/v1/docs").status_code == 404
        assert client.get("/api/v1/openapi.json").status_code == 200
    with TestClient(create_app(Configuracao(database_url=None, docs=True))) as client:
        assert client.get("/api/v1/docs").status_code == 200


def test_revisoes_esperadas_sao_as_heads_do_alembic(alembic_config: Config) -> None:
    assert revisoes_esperadas() == set(ScriptDirectory.from_config(alembic_config).get_heads())


def test_health() -> None:
    with TestClient(create_app(Configuracao(database_url=None))) as client:
        resposta = client.get("/api/v1/health")
    assert resposta.status_code == 200
    assert resposta.json() == {"status": "ok"}


def test_ready_sem_banco_configurado() -> None:
    with TestClient(create_app(Configuracao(database_url=None))) as client:
        resposta = client.get("/api/v1/ready")
    assert resposta.status_code == 503
    assert resposta.headers["content-type"] == "application/problem+json"
    assert resposta.json()["codigo"] == "banco-nao-configurado"


def test_ready_com_banco_inalcancavel(capsys: pytest.CaptureFixture[str]) -> None:
    app = create_app(Configuracao(database_url=make_url(INALCANCAVEL)))
    with TestClient(app) as client:
        resposta = client.get("/api/v1/ready")
    assert resposta.status_code == 503
    assert resposta.json()["codigo"] == "banco-indisponivel"
    saida = capsys.readouterr()
    for texto in (resposta.text, saida.out, saida.err):
        assert SECRET not in texto
        assert "127.0.0.1" not in texto


@pytest.mark.postgres
def test_ready_confere_a_revisao(temp_database: str, alembic_config: Config, papel_app: tuple[str, str]) -> None:
    """Banco vazio: esquema desatualizado. Depois do upgrade: pronto."""
    app = create_app(Configuracao(database_url=como_app(database_url(), papel_app)))
    assert app.state.engine.url.database == temp_database
    with TestClient(app) as client:
        vazio = client.get("/api/v1/ready")
        assert vazio.status_code == 503
        assert vazio.json()["codigo"] == "esquema-desatualizado"

        command.upgrade(alembic_config, "head")
        pronto = client.get("/api/v1/ready")
        assert pronto.status_code == 200
        assert pronto.json() == {"status": "pronto"}

    # Com o usuário dono, o RLS não valeria: a API não fica pronta (F06-04, Q2).
    with TestClient(create_app(Configuracao(database_url=database_url()))) as client:
        dono = client.get("/api/v1/ready")
        assert dono.status_code == 503
        assert dono.json()["codigo"] == "banco-usuario-dono"
