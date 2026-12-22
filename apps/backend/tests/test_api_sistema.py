"""API: configuração, `/health` e `/ready` (F06-02, #106)."""

from __future__ import annotations

import base64
import os
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from conftest import como_app
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url
from starlette.requests import Request

from senpai_backend.api.app import create_app, revisoes_esperadas
from senpai_backend.api.config import Configuracao, carregar
from senpai_backend.api.dependencias import COOKIE, cliente_mobile, token_sessao
from senpai_backend.api.erros import ProblemaHTTP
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


def test_cliente_mobile_so_com_a_variavel() -> None:
    """ADR 0011: o Bearer do app SenpAI Mobile fica desligado por padrão."""
    assert carregar({}).cliente_mobile is False
    assert carregar({"SENPAI_API_CLIENTE_MOBILE": "0"}).cliente_mobile is False
    assert carregar({"SENPAI_API_CLIENTE_MOBILE": " 1 "}).cliente_mobile is True
    with pytest.raises(ValueError, match="SENPAI_API_CLIENTE_MOBILE"):
        carregar({"SENPAI_API_CLIENTE_MOBILE": "sim"})


def test_mfa_desligado_so_com_origens_locais(tmp_path: object) -> None:
    """MFA-1 (ADR 0010): com SENPAI_MFA_OBRIGATORIO=0, uma origem que não seja local impede a API de subir."""
    base = {
        "SENPAI_CHAVE_SEGREDOS": base64.b64encode(os.urandom(32)).decode(),
        "SENPAI_EMAIL_DIR": str(tmp_path),
        "SENPAI_MFA_OBRIGATORIO": "0",
    }
    locais = carregar({**base, "SENPAI_API_ORIGENS": "http://localhost:5173,http://127.0.0.1:8080"})
    assert locais.identidade is not None and not locais.identidade.mfa_obrigatorio
    with pytest.raises(ValueError, match="SENPAI_MFA_OBRIGATORIO=0") as erro:
        carregar({**base, "SENPAI_API_ORIGENS": "http://localhost:5173,https://app.example"})
    assert "app.example" not in str(erro.value)
    publicado = carregar({**base, "SENPAI_MFA_OBRIGATORIO": "1", "SENPAI_API_ORIGENS": "https://app.example"})
    assert publicado.identidade is not None and publicado.identidade.mfa_obrigatorio


def test_tamanho_do_backup_da_preparacao() -> None:
    """ADR 0012: 5 MB por padrão, de 1 a 20."""
    assert carregar({}).backup_max_mb == 5
    assert carregar({"SENPAI_PREPARACAO_BACKUP_MAX_MB": " 20 "}).backup_max_mb == 20
    for valor in ("0", "21", "5MB", "-1"):
        with pytest.raises(ValueError, match="SENPAI_PREPARACAO_BACKUP_MAX_MB"):
            carregar({"SENPAI_PREPARACAO_BACKUP_MAX_MB": valor})


def _requisicao(cabecalhos: dict[str, str], mobile: bool = True) -> Request:
    app = SimpleNamespace(state=SimpleNamespace(config=Configuracao(database_url=None, cliente_mobile=mobile)))
    lista = [(k.lower().encode(), v.encode()) for k, v in cabecalhos.items()]
    return Request({"type": "http", "method": "GET", "headers": lista, "app": app})


def test_token_da_sessao_por_cookie_ou_bearer() -> None:
    """ADR 0011: cookie (navegador) ou Bearer (app, só no modo móvel); os dois juntos são recusados."""
    movel = {"X-Senpai-Cliente": "senpai-mobile"}
    assert token_sessao(_requisicao({})) is None
    assert token_sessao(_requisicao({"Cookie": f"{COOKIE}=abc"})) == "abc"
    assert token_sessao(_requisicao({**movel, "Authorization": "Bearer  xyz "})) == "xyz"
    assert token_sessao(_requisicao({**movel, "Authorization": "bearer xyz"})) == "xyz"
    recusas = [
        ({**movel, "Authorization": "Bearer xyz", "Cookie": f"{COOKIE}=abc"}, True, 400, "credencial-ambigua"),
        ({**movel, "Authorization": "Bearer xyz"}, False, 401, "nao-autenticado"),
        ({"Authorization": "Bearer xyz"}, True, 401, "nao-autenticado"),
        ({"X-Senpai-Cliente": "outro", "Authorization": "Bearer xyz"}, True, 401, "nao-autenticado"),
        ({**movel, "Authorization": "Basic eHl6"}, True, 401, "nao-autenticado"),
        ({**movel, "Authorization": "Bearer "}, True, 401, "nao-autenticado"),
        ({**movel, "Authorization": "Bearer"}, True, 401, "nao-autenticado"),
    ]
    for cabecalhos, mobile, status, codigo in recusas:
        with pytest.raises(ProblemaHTTP) as erro:
            token_sessao(_requisicao(cabecalhos, mobile))
        assert (erro.value.status, erro.value.codigo) == (status, codigo), cabecalhos
    assert cliente_mobile(_requisicao(movel)) is True
    assert cliente_mobile(_requisicao(movel, mobile=False)) is False
    assert cliente_mobile(_requisicao({})) is False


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
