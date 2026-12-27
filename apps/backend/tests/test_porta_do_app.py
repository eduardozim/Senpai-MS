"""Porta HTTPS do app SenpAI Camera no Wi-Fi (F08-08i, #262): a lista de rotas do nginx e o certificado."""

from __future__ import annotations

import importlib.util
import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType

import pytest

RAIZ = Path(__file__).resolve().parents[3]
CONF = RAIZ / "infrastructure" / "docker" / "celular" / "celular.conf"
UM_ID = "11111111-1111-4111-8111-111111111111"
AGORA = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)


def _permitidas() -> list[str]:
    bloco = re.search(r"\$rota_do_app \{(.*?)\n\}", CONF.read_text(encoding="utf-8"), re.DOTALL)
    assert bloco is not None
    return re.findall(r'^\s+"([^"]+)" 1;$', bloco.group(1), re.MULTILINE)


def _passa(pedido: str) -> bool:
    """Como o `map` do nginx: igual, ou a expressão depois do `~` (o `\\z` do PCRE é o `\\Z` do Python)."""
    return any(
        re.search(p[1:].replace(r"\z", r"\Z"), pedido) if p.startswith("~") else p == pedido for p in _permitidas()
    )


def _operacoes() -> list[tuple[str, str]]:
    contrato = json.loads((RAIZ / "apps" / "backend" / "openapi.json").read_text(encoding="utf-8"))
    return [(metodo.upper(), rota) for rota, metodos in contrato["paths"].items() for metodo in metodos]


def test_so_as_rotas_do_app() -> None:
    abertas = {f"{m} {r}" for m, r in _operacoes() if _passa(f"{m} {re.sub('{[^}]+}', UM_ID, r)}")}
    assert abertas == {
        "POST /api/v1/auth/login",
        "POST /api/v1/auth/mfa/verificar",
        "POST /api/v1/auth/mfa/celular/desafio",
        "POST /api/v1/auth/mfa/celular/verificar",
        "POST /api/v1/auth/logout",
        "GET /api/v1/me",
        "GET /api/v1/termos",
        "GET /api/v1/me/consentimentos",
        "POST /api/v1/me/consentimentos",
        "DELETE /api/v1/me/consentimentos/{consentimento_id}",
        "GET /api/v1/me/tarefas/{tarefa_id}",
        "POST /api/v1/me/tarefas/{tarefa_id}/cancelar",
        "GET /api/v1/me/preparacao/backup/versao",
        "GET /api/v1/me/preparacao/backup",
        "PUT /api/v1/me/preparacao/backup",
        "POST /api/v1/me/preparacao/fotos",
        "POST /api/v1/me/preparacao/fotos/{foto_id}/concluir",
        "POST /api/v1/me/preparacao/ia/fichas",
        "POST /api/v1/me/preparacao/ia/leituras",
        "PUT /api/v1/me/cameras/{camera_id}",
        "DELETE /api/v1/me/cameras/{camera_id}",
        "POST /api/v1/me/celulares",
        "DELETE /api/v1/me/celulares/{celular_id}",
    }
    # Nenhuma linha da lista sobra: cada uma corresponde a uma rota do contrato.
    assert len(_permitidas()) == len(abertas)


@pytest.mark.parametrize(
    "pedido",
    [
        "GET /api/v1/dojos",
        "POST /api/v1/auth/cadastro",
        "GET /api/v1/admin/dojos",
        "POST /api/v1/interno/gateway/autorizar",
        "GET /api/v1/me/cameras",
        "GET /api/v1/me/celulares",
        "DELETE /api/v1/me",
        "GET /api/v1/me/",
        f"DELETE /api/v1/me/cameras/{UM_ID}/x",
        f"DELETE /api/v1/me/cameras/{UM_ID}\n",  # o `$` deixaria passar
        "GET /api/v1/openapi.json",
        "GET /",
    ],
)
def test_o_resto_fica_fechado(pedido: str) -> None:
    assert not _passa(pedido)


# --- Certificado -------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def ferramenta() -> ModuleType:
    spec = importlib.util.spec_from_file_location("certificado_celular", RAIZ / "tools/dev/certificado_celular.py")
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_certificado_criado_uma_vez(ferramenta: ModuleType, tmp_path: Path) -> None:
    pasta = tmp_path / "SenpAI" / "celular"
    primeiro, novo = ferramenta.preparar(pasta, AGORA)
    assert novo and re.fullmatch(r"([0-9A-F]{4} ){3}[0-9A-F]{4}", ferramenta.codigo(primeiro))
    segundo, novo = ferramenta.preparar(pasta, AGORA + timedelta(days=300))
    assert not novo and ferramenta.codigo(segundo) == ferramenta.codigo(primeiro)
    outro, _ = ferramenta.preparar(tmp_path / "outro", AGORA)
    assert ferramenta.codigo(outro) != ferramenta.codigo(primeiro)

    with pytest.raises(ferramenta.CertificadoError, match="venceu"):
        ferramenta.preparar(pasta, AGORA + timedelta(days=6 * 365))
    # A chave de outro par, ou só um dos arquivos: para com um aviso, sem criar por cima.
    (pasta / "chave.pem").write_bytes((tmp_path / "outro" / "chave.pem").read_bytes())
    with pytest.raises(ferramenta.CertificadoError, match="mesmo par"):
        ferramenta.preparar(pasta, AGORA)
    (pasta / "certificado.pem").unlink()
    with pytest.raises(ferramenta.CertificadoError, match="incompleto") as erro:
        ferramenta.preparar(pasta, AGORA)
    assert "PRIVATE" not in str(erro.value) and not (pasta / "certificado.pem").exists()


def test_ip_do_computador_na_rede(ferramenta: ModuleType) -> None:
    enderecos = ["172.20.0.1", "192.168.50.7"]
    assert ferramenta.ip_nas_redes("192.168.50.0/24, 10.0.0.0/8", enderecos) == "192.168.50.7"
    assert ferramenta.ip_nas_redes("192.168.51.0/24", enderecos) is None
    assert ferramenta.ip_nas_redes("", enderecos) is None


def test_a_ferramenta_nao_mostra_a_chave(
    ferramenta: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.argv", ["x", str(tmp_path / "c"), "192.168.50.0/24"])
    assert ferramenta.main() == 0
    saida = capsys.readouterr()
    assert [linha.partition("=")[0] for linha in saida.out.splitlines()] == ["ip", "codigo", "novo"]
    (tmp_path / "c" / "chave.pem").write_text("estragada", encoding="utf-8")
    assert ferramenta.main() == 1
    saida = capsys.readouterr()
    assert saida.out == "" and "ilegível" in saida.err and "estragada" not in saida.err
