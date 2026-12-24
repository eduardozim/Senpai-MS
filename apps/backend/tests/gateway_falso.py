"""Gateway MediaMTX falso para os testes da fonte RTSP (F08-08b, #233): os caminhos ficam num dicionário."""

from __future__ import annotations

import dataclasses
import ipaddress
from typing import Any

from senpai_backend.midia import gateway

SEGREDO = "s" * 40
CONFIG = gateway.ConfigGateway(
    api="http://gateway-falso:9997",
    segredo=SEGREDO,
    redes=(ipaddress.IPv4Network("192.168.50.0/24"),),
    whep="http://127.0.0.1:8889",
)
SENHA_CELULAR = "Senha.do.celular-123"
ENDERECO = f"rtsp://celular:{SENHA_CELULAR}@192.168.50.10:8554/live"


class GatewayFalso(gateway.Gateway):
    def __init__(self) -> None:  # sem super(): não abre conexão
        self.caminhos: dict[str, str] = {}
        self.falhar: set[str] = set()
        self.chamadas: list[str] = []

    def _operacao(self, nome: str) -> None:
        self.chamadas.append(nome)
        if nome in self.falhar:
            raise gateway.GatewayIndisponivel

    def colocar(self, nome: str, endereco: str) -> None:
        self._operacao("colocar")
        self.caminhos[nome] = endereco

    def apagar(self, nome: str) -> None:
        self._operacao("apagar")
        self.caminhos.pop(nome, None)

    def nomes(self) -> list[str]:
        self._operacao("nomes")
        return list(self.caminhos)


def ligar(app: Any) -> GatewayFalso:
    """Liga a fonte RTSP na app de teste, com o gateway falso."""
    falso = GatewayFalso()
    app.state.config = dataclasses.replace(app.state.config, gateway=CONFIG)
    app.state.gateway = falso
    return falso
