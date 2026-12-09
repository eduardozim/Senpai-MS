"""Cancelamento cooperativo de uma análise (achado V5).

O legado consulta um ``is_cancelled()`` entre lotes de até 64 frames e devolve ``None``. Aqui o
cancelamento é um ``CancelToken`` (seguro entre threads) e o resultado é a exceção explícita
``Cancelled``, que diz em que ponto a leitura parou.
"""

from __future__ import annotations

import threading
from typing import Optional


class Cancelled(Exception):
    """A análise foi cancelada; ``frames_read`` diz quantos frames chegaram a ser lidos."""

    def __init__(self, frames_read: int = 0):
        super().__init__(f"cancelado após {frames_read} frame(s)")
        self.frames_read = frames_read


class CancelToken:
    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def raise_if_cancelled(self, frames_read: int = 0) -> None:
        if self._event.is_set():
            raise Cancelled(frames_read)


def is_cancelled(token: Optional[CancelToken]) -> bool:
    return token is not None and token.cancelled
