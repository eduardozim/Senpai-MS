"""Identidade sem banco: chaves, senhas, TOTP, tokens, e-mail e configuração (F06-03, #108)."""

from __future__ import annotations

import base64
import email
import email.policy
import os
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from cryptography.exceptions import InvalidTag

from senpai_backend.identidade import senhas, tokens, totp
from senpai_backend.identidade.chaves import CHAVE_ENV, Chaves
from senpai_backend.identidade.config import EMAIL_DIR_ENV, carregar
from senpai_backend.identidade.email import EmailEmPasta, Mensagem
from senpai_backend.identidade.erros import ConfigIdentidadeError, ErroIdentidade
from senpai_backend.identidade.servico import idade, normalizar_email

CHAVE = base64.b64encode(bytes(range(32))).decode()

# --- Chaves -----------------------------------------------------------------------------------------------------


def test_chaves_cifram_com_contexto() -> None:
    chaves = Chaves.de_base64(CHAVE)
    blob = chaves.cifrar(b"segredo", b"usuario-1")
    assert b"segredo" not in blob
    assert chaves.decifrar(blob, b"usuario-1") == b"segredo"
    with pytest.raises(InvalidTag):
        chaves.decifrar(blob, b"usuario-2")
    assert chaves.cifrar(b"segredo", b"usuario-1") != blob  # nonce novo a cada vez


def test_chaves_hmac_estavel_e_dependente_da_chave() -> None:
    a, b = Chaves.de_base64(CHAVE), Chaves(os.urandom(32))
    assert a.hmac("10.0.0.1") == Chaves.de_base64(CHAVE).hmac("10.0.0.1")
    assert a.hmac("10.0.0.1") != b.hmac("10.0.0.1")
    assert len(a.hmac("x")) == 64


@pytest.mark.parametrize("texto", ["não é base64!", base64.b64encode(b"curta").decode()])
def test_chave_invalida(texto: str) -> None:
    with pytest.raises(ConfigIdentidadeError) as erro:
        Chaves.de_base64(texto)
    assert CHAVE_ENV in str(erro.value)
    assert texto not in str(erro.value)


# --- Senhas -----------------------------------------------------------------------------------------------------


def test_politica_de_senha() -> None:
    assert senhas.validar("b" * 11 + "c", "x@y.z") == "b" * 11 + "c"
    assert senhas.validar("a" * 128, "x@y.z") == "a" * 128
    # NFKC: a ligadura "ﬁ" vira "fi" antes de medir e de gerar o hash.
    assert senhas.validar("ﬁ" * 6 + "abcdef", "x@y.z") == "fi" * 6 + "abcdef"
    for ruim in ("a" * 11, "a" * 129, "Pessoa@Example.org"):
        with pytest.raises(ErroIdentidade) as erro:
            senhas.validar(ruim, "pessoa@example.org")
        assert erro.value.codigo == "senha-fraca"


def test_senhas_vazadas(monkeypatch: pytest.MonkeyPatch) -> None:
    """F06-08a (#124; U3): a lista é conferida pelo SHA-256 e compara sem maiúsculas."""
    assert len(senhas.vazadas()) == 46146
    for vazada in ("password1234", "PASSWORD1234", "a" * 12):
        with pytest.raises(ErroIdentidade) as erro:
            senhas.validar(vazada, "x@y.z")
        assert erro.value.codigo == "senha-fraca"
    assert senhas.validar("password1234", "x@y.z", conferir_vazadas=False) == "password1234"
    senhas.vazadas.cache_clear()
    monkeypatch.setattr(senhas, "VAZADAS_SHA256", "0" * 64)
    try:
        with pytest.raises(RuntimeError, match="SHA-256"):
            senhas.validar("uma senha longa o bastante", "x@y.z")
    finally:
        senhas.vazadas.cache_clear()


def test_hash_argon2id() -> None:
    hash_ = senhas.gerar_hash("uma senha longa o bastante")
    assert hash_.startswith("$argon2id$v=19$m=65536,t=3,p=4$")
    assert senhas.conferir(hash_, "uma senha longa o bastante")
    assert not senhas.conferir(hash_, "outra senha longa o bastante")
    assert not senhas.conferir("nao-e-um-hash", "qualquer")
    assert not senhas.precisa_rehash(hash_)
    senhas.conferir_ficticio("qualquer coisa")


# --- TOTP (vetores da RFC 6238, apêndice B, SHA-1, com 6 dígitos) ------------------------------------------------

RFC_SEGREDO = base64.b32encode(b"12345678901234567890").decode()


@pytest.mark.parametrize(
    ("instante", "codigo"),
    [(59, "287082"), (1111111109, "081804"), (1111111111, "050471"), (1234567890, "005924"), (2000000000, "279037")],
)
def test_totp_vetores_da_rfc(instante: int, codigo: str) -> None:
    agora = datetime.fromtimestamp(instante, UTC)
    assert totp.conferir(RFC_SEGREDO, codigo, agora, None) == instante // 30


def test_totp_tolerancia_e_reuso() -> None:
    agora = datetime.fromtimestamp(1111111111, UTC)
    passo = 1111111111 // 30
    assert totp.conferir(RFC_SEGREDO, "050471", agora + timedelta(seconds=30), None) == passo
    assert totp.conferir(RFC_SEGREDO, "050471", agora + timedelta(seconds=60), None) is None
    # O mesmo passo, ou um anterior, não vale de novo.
    assert totp.conferir(RFC_SEGREDO, "050471", agora, passo) is None
    assert totp.conferir(RFC_SEGREDO, "050471", agora, passo - 1) == passo
    for invalido in ("", "12345", "1234567", "abcdef", "05047 1"):
        assert totp.conferir(RFC_SEGREDO, invalido, agora, None) is None


def test_totp_segredo_e_uri() -> None:
    segredo = totp.novo_segredo()
    assert len(segredo) == 32
    assert base64.b32decode(segredo)
    uri = totp.uri(segredo, "pessoa@example.org")
    assert uri.startswith("otpauth://totp/SenpAI:pessoa%40example.org?")
    assert f"secret={segredo}" in uri and "issuer=SenpAI" in uri


# --- Tokens -----------------------------------------------------------------------------------------------------


def test_tokens() -> None:
    token, resumo = tokens.novo()
    assert len(token) >= 43 and resumo == tokens.resumo(token) and len(resumo) == 64
    assert tokens.novo()[0] != token


def test_codigos_de_recuperacao() -> None:
    codigos = tokens.novos_codigos()
    assert len(codigos) == 10 and len(set(codigos)) == 10
    for codigo in codigos:
        assert len(codigo) == 11 and codigo[5] == "-"
        assert not set(codigo.replace("-", "")) & set("0O1ILU")
    assert tokens.normalizar_codigo(" abcde-fghjk ") == "ABCDEFGHJK"
    assert tokens.normalizar_codigo("ABCDE FGHJK") == "ABCDEFGHJK"


# --- E-mail -----------------------------------------------------------------------------------------------------


def test_email_em_pasta(tmp_path: Path) -> None:
    enviador = EmailEmPasta(tmp_path / "emails" / "novo")
    enviador.enviar(Mensagem(para="pessoa@example.org", assunto="Olá", corpo="Corpo com acentuação\n"))
    [arquivo] = list((tmp_path / "emails" / "novo").glob("*.eml"))
    mensagem = email.message_from_bytes(arquivo.read_bytes(), policy=email.policy.default)
    assert mensagem["To"] == "pessoa@example.org"
    assert mensagem["Subject"] == "Olá"
    corpo = mensagem.get_payload(decode=True)
    assert isinstance(corpo, bytes) and "acentuação" in corpo.decode("utf-8")


def test_email_recusa_pasta_no_repositorio(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    with pytest.raises(ConfigIdentidadeError):
        EmailEmPasta(tmp_path / "emails")
    assert not (tmp_path / "emails").exists()


# --- Configuração -----------------------------------------------------------------------------------------------


def test_config_desligada_sem_chave_ou_pasta(tmp_path: Path) -> None:
    assert carregar({}) is None
    assert carregar({CHAVE_ENV: CHAVE}) is None
    assert carregar({EMAIL_DIR_ENV: str(tmp_path)}) is None


def test_config_padroes_e_valores(tmp_path: Path) -> None:
    base = {CHAVE_ENV: CHAVE, EMAIL_DIR_ENV: str(tmp_path)}
    padrao = carregar(base)
    assert padrao is not None
    assert (padrao.app_url, padrao.idade_minima) == ("http://127.0.0.1:8000", 18)
    assert (padrao.inatividade, padrao.duracao_maxima) == (timedelta(minutes=60), timedelta(hours=12))
    assert (padrao.senhas_vazadas, padrao.convites_pendentes, padrao.convites_por_hora) == (True, 50, 20)
    config = carregar(
        {
            **base,
            "SENPAI_APP_URL": "https://app.example/",
            "SENPAI_IDADE_MINIMA": "16",
            "SENPAI_SESSAO_INATIVIDADE_MIN": "30",
            "SENPAI_SESSAO_MAXIMA_H": "8",
            "SENPAI_SENHAS_VAZADAS": "0",
            "SENPAI_CONVITES_PENDENTES_MAX": "3",
            "SENPAI_CONVITES_POR_HORA": "2",
        }
    )
    assert config is not None
    assert (config.app_url, config.idade_minima) == ("https://app.example", 16)
    assert (config.inatividade, config.duracao_maxima) == (timedelta(minutes=30), timedelta(hours=8))
    assert (config.senhas_vazadas, config.convites_pendentes, config.convites_por_hora) == (False, 3, 2)
    ligada = carregar({**base, "SENPAI_SENHAS_VAZADAS": "1"})
    assert ligada is not None and ligada.senhas_vazadas


@pytest.mark.parametrize(
    ("variavel", "valor"),
    [
        ("SENPAI_APP_URL", "ftp://x"),
        ("SENPAI_IDADE_MINIMA", "dezoito"),
        ("SENPAI_IDADE_MINIMA", "0"),
        ("SENPAI_SESSAO_MAXIMA_H", "100000"),
        ("SENPAI_SENHAS_VAZADAS", "sim"),
        ("SENPAI_MFA_OBRIGATORIO", "nao"),
        ("SENPAI_CONVITES_POR_HORA", "0"),
    ],
)
def test_config_invalida(tmp_path: Path, variavel: str, valor: str) -> None:
    with pytest.raises(ConfigIdentidadeError) as erro:
        carregar({CHAVE_ENV: CHAVE, EMAIL_DIR_ENV: str(tmp_path), variavel: valor})
    assert variavel in str(erro.value)


def test_config_mfa_obrigatorio_e_trava_local(tmp_path: Path) -> None:
    """MFA-1 (ADR 0010): padrão 1; o 0 só com SENPAI_APP_URL local, e a mensagem não repete o valor."""
    base = {CHAVE_ENV: CHAVE, EMAIL_DIR_ENV: str(tmp_path)}
    padrao = carregar(base)
    assert padrao is not None and padrao.mfa_obrigatorio
    ligado = carregar({**base, "SENPAI_MFA_OBRIGATORIO": "1", "SENPAI_APP_URL": "https://app.example"})
    assert ligado is not None and ligado.mfa_obrigatorio
    for url in ("", "http://localhost:8091", "http://127.0.0.1:5173/", "http://[::1]:8080"):
        desligado = carregar({**base, "SENPAI_MFA_OBRIGATORIO": "0", "SENPAI_APP_URL": url})
        assert desligado is not None and not desligado.mfa_obrigatorio, url
    for url in ("https://app.example", "http://localhost.example", "http://10.0.0.1", "http://[::1"):
        with pytest.raises(ConfigIdentidadeError) as erro:
            carregar({**base, "SENPAI_MFA_OBRIGATORIO": "0", "SENPAI_APP_URL": url})
        assert "SENPAI_MFA_OBRIGATORIO" in str(erro.value) and url not in str(erro.value)


# --- Regras simples do serviço ----------------------------------------------------------------------------------


def test_idade() -> None:
    hoje = date(2026, 12, 15)
    assert idade(date(2008, 12, 15), hoje) == 18
    assert idade(date(2008, 12, 16), hoje) == 17
    assert idade(date(2008, 11, 30), hoje) == 18


def test_normalizar_email() -> None:
    assert normalizar_email("  Pessoa@Example.ORG ") == "pessoa@example.org"
    for ruim in ("sem-arroba", "a@b", "a b@c.d", "x" * 250 + "@a.bc"):
        with pytest.raises(ErroIdentidade) as erro:
            normalizar_email(ruim)
        assert erro.value.codigo == "email-invalido"
