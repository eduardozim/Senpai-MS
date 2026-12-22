"""Configuração da identidade, lida das variáveis de ambiente (decisões P3, P6, P7 e P8; ADR 0007).

Desde a F06-08a (#124): `SENPAI_SENHAS_VAZADAS` (`0` desliga a lista de senhas vazadas; U3),
`SENPAI_CONVITES_PENDENTES_MAX` (50) e `SENPAI_CONVITES_POR_HORA` (20) (U4).

MFA-1 (ADR 0010): `SENPAI_MFA_OBRIGATORIO`, 0 ou 1, padrão 1. Com 0, a conta sem MFA ativado entra sem configurá-lo;
a conta com MFA ativo continua verificando o código. O 0 é só para testes locais: com ele a API não sobe se
`SENPAI_APP_URL` (ou, em `senpai_backend.api.config`, alguma origem) não for localhost, 127.0.0.1 ou ::1.

A identidade só liga com `SENPAI_CHAVE_SEGREDOS` e `SENPAI_EMAIL_DIR`. Sem as duas, as rotas respondem 503
(`identidade-nao-configurada`). Valores inválidos impedem a API de subir; a mensagem cita a variável, não o valor.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

from senpai_backend.identidade.chaves import CHAVE_ENV, Chaves
from senpai_backend.identidade.erros import ConfigIdentidadeError

EMAIL_DIR_ENV = "SENPAI_EMAIL_DIR"
APP_URL_ENV = "SENPAI_APP_URL"
IDADE_ENV = "SENPAI_IDADE_MINIMA"
INATIVIDADE_ENV = "SENPAI_SESSAO_INATIVIDADE_MIN"
MAXIMA_ENV = "SENPAI_SESSAO_MAXIMA_H"
VAZADAS_ENV = "SENPAI_SENHAS_VAZADAS"
PENDENTES_ENV = "SENPAI_CONVITES_PENDENTES_MAX"
POR_HORA_ENV = "SENPAI_CONVITES_POR_HORA"
MFA_ENV = "SENPAI_MFA_OBRIGATORIO"
HOSTS_LOCAIS = ("localhost", "127.0.0.1", "::1")

APP_URL_PADRAO = "http://127.0.0.1:8000"
IDADE_PADRAO = 18
INATIVIDADE_PADRAO_MIN = 60
MAXIMA_PADRAO_H = 12
PENDENTES_PADRAO = 50
POR_HORA_PADRAO = 20


@dataclass(frozen=True)
class ConfigIdentidade:
    chaves: Chaves
    email_dir: Path
    app_url: str = APP_URL_PADRAO
    idade_minima: int = IDADE_PADRAO
    inatividade: timedelta = timedelta(minutes=INATIVIDADE_PADRAO_MIN)
    duracao_maxima: timedelta = timedelta(hours=MAXIMA_PADRAO_H)
    pre_sessao: timedelta = timedelta(minutes=5)
    validade_confirmacao: timedelta = timedelta(hours=24)
    validade_recuperacao: timedelta = timedelta(minutes=30)
    validade_responsavel: timedelta = timedelta(days=7)  # link enviado ao responsável pelo menor (F06-07c1, T7)
    prazo_exclusao: timedelta = timedelta(days=7)  # até a exclusão rodar; o link de cancelamento vale o mesmo (T10)
    senhas_vazadas: bool = True  # F06-08a, U3
    convites_pendentes: int = PENDENTES_PADRAO  # por dojo (U4)
    convites_por_hora: int = POR_HORA_PADRAO  # por pessoa, em cada dojo (U4)
    mfa_obrigatorio: bool = True  # MFA-1: 0 só em ambiente local


def _inteiro(source: Mapping[str, str], nome: str, padrao: int, minimo: int, maximo: int) -> int:
    texto = source.get(nome, "").strip()
    if not texto:
        return padrao
    try:
        valor = int(texto)
    except ValueError:
        raise ConfigIdentidadeError(f"{nome} precisa ser um número inteiro") from None
    if not minimo <= valor <= maximo:
        raise ConfigIdentidadeError(f"{nome} precisa ficar entre {minimo} e {maximo}")
    return valor


def _ligado(source: Mapping[str, str], nome: str) -> bool:
    texto = source.get(nome, "").strip()
    if texto not in ("", "0", "1"):
        raise ConfigIdentidadeError(f"{nome} precisa ser 0 ou 1")
    return texto != "0"


def local(url: str) -> bool:
    """Se a URL aponta para a própria máquina (localhost, 127.0.0.1 ou ::1)."""
    try:
        return urlsplit(url).hostname in HOSTS_LOCAIS
    except ValueError:
        return False


def idade_minima(source: Mapping[str, str]) -> int:
    """Também usada pela linha de comando, que corrige a data de nascimento (F06-07c1, #118; T9)."""
    return _inteiro(source, IDADE_ENV, IDADE_PADRAO, 1, 120)


def carregar(source: Mapping[str, str]) -> ConfigIdentidade | None:
    chave = source.get(CHAVE_ENV, "").strip()
    pasta = source.get(EMAIL_DIR_ENV, "").strip()
    if not chave or not pasta:
        return None
    app_url = source.get(APP_URL_ENV, "").strip().rstrip("/") or APP_URL_PADRAO
    if not app_url.startswith(("http://", "https://")):
        raise ConfigIdentidadeError(f"{APP_URL_ENV} precisa começar com http:// ou https://")
    mfa_obrigatorio = _ligado(source, MFA_ENV)
    if not mfa_obrigatorio and not local(app_url):
        raise ConfigIdentidadeError(f"{MFA_ENV}=0 só vale com {APP_URL_ENV} local (localhost, 127.0.0.1 ou ::1)")
    return ConfigIdentidade(
        chaves=Chaves.de_base64(chave),
        email_dir=Path(pasta),
        app_url=app_url,
        idade_minima=idade_minima(source),
        inatividade=timedelta(minutes=_inteiro(source, INATIVIDADE_ENV, INATIVIDADE_PADRAO_MIN, 1, 24 * 60)),
        duracao_maxima=timedelta(hours=_inteiro(source, MAXIMA_ENV, MAXIMA_PADRAO_H, 1, 24 * 30)),
        senhas_vazadas=_ligado(source, VAZADAS_ENV),
        convites_pendentes=_inteiro(source, PENDENTES_ENV, PENDENTES_PADRAO, 1, 100_000),
        convites_por_hora=_inteiro(source, POR_HORA_ENV, POR_HORA_PADRAO, 1, 100_000),
        mfa_obrigatorio=mfa_obrigatorio,
    )
