"""MFA por TOTP, RFC 6238 (decisões N1, P1 e P3; F06-03, #108).

30 segundos, 6 dígitos e HMAC-SHA1, os valores que os apps autenticadores aceitam. Tolerância de um passo para
cada lado. Um passo já aceito não vale de novo, nem um anterior a ele.
"""

from __future__ import annotations

import hmac
import re
from datetime import datetime

import pyotp

PASSO_S = 30
DIGITOS = 6
EMISSOR = "SenpAI"
_CODIGO = re.compile(r"[0-9]{6}")


def novo_segredo() -> str:
    """Segredo em base32, com 160 bits."""
    return pyotp.random_base32()


def uri(segredo: str, email: str) -> str:
    """URI `otpauth://` para o QR do app autenticador."""
    return pyotp.TOTP(segredo, digits=DIGITOS, interval=PASSO_S).provisioning_uri(name=email, issuer_name=EMISSOR)


def eh_codigo_totp(codigo: str) -> bool:
    return _CODIGO.fullmatch(codigo) is not None


def conferir(segredo: str, codigo: str, agora: datetime, ultimo_passo: int | None) -> int | None:
    """O passo aceito, ou None. Compara em tempo constante."""
    if not eh_codigo_totp(codigo):
        return None
    totp = pyotp.TOTP(segredo, digits=DIGITOS, interval=PASSO_S)
    atual = int(agora.timestamp()) // PASSO_S
    for passo in (atual - 1, atual, atual + 1):
        if ultimo_passo is not None and passo <= ultimo_passo:
            continue
        if hmac.compare_digest(totp.at(passo * PASSO_S), codigo):
            return passo
    return None
