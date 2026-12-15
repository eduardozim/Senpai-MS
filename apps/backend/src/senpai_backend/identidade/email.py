"""Envio de e-mail (decisões N2 e P6; F06-03, #108).

`EnviadorEmail` é a interface; um provedor real só entra na F12, com aprovação. A implementação local,
`EmailEmPasta`, grava cada mensagem como `.eml` numa pasta fora de qualquer repositório Git.

Cuidado: as mensagens têm links com tokens válidos (confirmação por 24 h, recuperação por 30 min).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from email.message import EmailMessage
from pathlib import Path
from typing import Protocol

from senpai_backend.identidade.erros import ConfigIdentidadeError

REMETENTE = "SenpAI <nao-responda@senpai.invalid>"


@dataclass(frozen=True)
class Mensagem:
    para: str
    assunto: str
    corpo: str


class EnviadorEmail(Protocol):
    def enviar(self, mensagem: Mensagem) -> None: ...


class EmailEmPasta:
    def __init__(self, pasta: Path) -> None:
        destino = pasta.resolve()
        for parte in (destino, *destino.parents):
            if (parte / ".git").exists():
                raise ConfigIdentidadeError("SENPAI_EMAIL_DIR precisa ficar fora de qualquer repositório Git")
        destino.mkdir(parents=True, exist_ok=True)
        self.pasta = destino

    def enviar(self, mensagem: Mensagem) -> None:
        msg = EmailMessage()
        msg["From"] = REMETENTE
        msg["To"] = mensagem.para
        msg["Subject"] = mensagem.assunto
        msg.set_content(mensagem.corpo)
        nome = f"{datetime.now(UTC):%Y%m%dT%H%M%S%fZ}_{uuid.uuid4().hex[:8]}.eml"
        (self.pasta / nome).write_bytes(bytes(msg))
