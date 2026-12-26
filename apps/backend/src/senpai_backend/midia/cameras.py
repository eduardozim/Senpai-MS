"""Celulares anunciados na conta (F08-08f, #256; decisões P1 a P3 e CC1 a CC3).

O app SenpAI Camera anuncia o celular e renova o anúncio; a luta ao vivo usa a câmera sem que o endereço passe pelo
navegador. Tudo fica só na memória deste processo: o endereço nunca vai para o banco, os logs, a auditoria ou uma
resposta. Se a API reiniciar, o app anuncia de novo em até `RENOVAR`. Com mais de um processo da API, será preciso um
armazenamento compartilhado; o gateway também é só local (ADR 0016).

- **Anúncio:** vence em `VALIDADE` sem renovação. Até `LIMITE` câmeras por conta. A chave é a conta mais o id que o app
  sorteou na instalação: ids iguais em contas diferentes não se misturam.
- **Uso:** a transmissão que recebeu a câmera a segura. Quem chama confere no banco se essa transmissão continua viva
  (`rotas.cameras.em_uso`), porque uma aba fechada não avisa.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal

from senpai_backend.midia.erros import ErroMidia

Estado = Literal["pronta", "pausada"]

LIMITE = 4
RENOVAR = timedelta(seconds=15)
VALIDADE = timedelta(seconds=45)
# Uma transmissão sem nenhum quadro há mais que isso não segura a câmera. Passa dos 2 minutos da reconexão (RC4).
USO_PARADO = timedelta(minutes=3)


@dataclass(frozen=True)
class Camera:
    id: uuid.UUID
    usuario_id: uuid.UUID
    sessao_id: uuid.UUID  # a sessão do app: encerrada, o anúncio deixa de valer
    nome: str
    estado: Estado
    endereco: str = field(repr=False)  # nunca aparece numa exceção ou num log
    expira: datetime


@dataclass(frozen=True)
class Uso:
    transmissao_id: uuid.UUID
    dojo_id: uuid.UUID
    usuario_id: uuid.UUID
    camera_id: uuid.UUID
    endereco: str = field(repr=False)


class Cameras:
    """As rotas rodam em threads: cada operação é uma só passagem pela trava."""

    def __init__(self) -> None:
        self._trava = threading.Lock()
        self._cameras: dict[tuple[uuid.UUID, uuid.UUID], Camera] = {}
        self._usos: dict[uuid.UUID, Uso] = {}

    def _vencer(self, agora: datetime) -> None:
        for chave in [chave for chave, camera in self._cameras.items() if camera.expira <= agora]:
            del self._cameras[chave]

    def anunciar(self, camera: Camera, agora: datetime) -> None:
        """Põe ou renova a câmera; `limite-cameras` se a conta já tem outras 4 vigentes."""
        with self._trava:
            self._vencer(agora)
            chave = (camera.usuario_id, camera.id)
            if chave not in self._cameras and sum(u == camera.usuario_id for u, _ in self._cameras) >= LIMITE:
                raise ErroMidia("limite-cameras")
            self._cameras[chave] = camera

    def desligar(self, usuario_id: uuid.UUID, camera_id: uuid.UUID) -> None:
        with self._trava:
            self._cameras.pop((usuario_id, camera_id), None)

    def da_conta(self, usuario_id: uuid.UUID, agora: datetime) -> list[Camera]:
        with self._trava:
            self._vencer(agora)
            minhas = [c for c in self._cameras.values() if c.usuario_id == usuario_id]
        return sorted(minhas, key=lambda c: (c.nome.casefold(), c.id))

    def uso(self, usuario_id: uuid.UUID, camera_id: uuid.UUID) -> Uso | None:
        """Quem segura a câmera."""
        with self._trava:
            return self._quem_usa(usuario_id, camera_id)

    def _quem_usa(self, usuario_id: uuid.UUID, camera_id: uuid.UUID) -> Uso | None:
        iguais = (u for u in self._usos.values() if u.usuario_id == usuario_id and u.camera_id == camera_id)
        return next(iguais, None)

    def uso_da_transmissao(self, transmissao_id: uuid.UUID) -> Uso | None:
        with self._trava:
            return self._usos.get(transmissao_id)

    def usar(self, uso: Uso, no_lugar_de: Uso | None) -> None:
        """A transmissão passa a segurar a câmera. `no_lugar_de` é quem a segurava quando a rota conferiu: se outra
        transmissão a pegou nesse meio-tempo, `camera-em-uso`."""
        with self._trava:
            atual = self._quem_usa(uso.usuario_id, uso.camera_id)
            if atual is not None and atual.transmissao_id != uso.transmissao_id:
                if atual != no_lugar_de:
                    raise ErroMidia("camera-em-uso")
                del self._usos[atual.transmissao_id]
            self._usos[uso.transmissao_id] = uso

    def soltar(self, transmissao_id: uuid.UUID) -> None:
        with self._trava:
            self._usos.pop(transmissao_id, None)
