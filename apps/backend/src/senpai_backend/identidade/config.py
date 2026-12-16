"""Configuração da identidade, lida das variáveis de ambiente (decisões P3, P6, P7 e P8; ADR 0007).

A identidade só liga com `SENPAI_CHAVE_SEGREDOS` e `SENPAI_EMAIL_DIR`. Sem as duas, as rotas respondem 503
(`identidade-nao-configurada`). Valores inválidos impedem a API de subir; a mensagem cita a variável, não o valor.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from senpai_backend.identidade.chaves import CHAVE_ENV, Chaves
from senpai_backend.identidade.erros import ConfigIdentidadeError

EMAIL_DIR_ENV = "SENPAI_EMAIL_DIR"
APP_URL_ENV = "SENPAI_APP_URL"
IDADE_ENV = "SENPAI_IDADE_MINIMA"
INATIVIDADE_ENV = "SENPAI_SESSAO_INATIVIDADE_MIN"
MAXIMA_ENV = "SENPAI_SESSAO_MAXIMA_H"

APP_URL_PADRAO = "http://127.0.0.1:8000"
IDADE_PADRAO = 18
INATIVIDADE_PADRAO_MIN = 60
MAXIMA_PADRAO_H = 12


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
    return ConfigIdentidade(
        chaves=Chaves.de_base64(chave),
        email_dir=Path(pasta),
        app_url=app_url,
        idade_minima=idade_minima(source),
        inatividade=timedelta(minutes=_inteiro(source, INATIVIDADE_ENV, INATIVIDADE_PADRAO_MIN, 1, 24 * 60)),
        duracao_maxima=timedelta(hours=_inteiro(source, MAXIMA_ENV, MAXIMA_PADRAO_H, 1, 24 * 30)),
    )
