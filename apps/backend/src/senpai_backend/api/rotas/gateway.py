"""Gancho de autorização do gateway MediaMTX (F08-08b, #233; ADR 0016, decisões G5, G6, B5 e B6).

O MediaMTX (`authMethod: http`) chama `POST /api/v1/interno/gateway/autorizar?chave=<segredo>` a cada pedido, com
`user`, `password`, `token`, `action`, `path` e `protocol` no corpo, e só aceita uma resposta 2xx. A rota:

- fica fora do OpenAPI, e o nginx responde 404 para `/api/v1/interno/` (só a rede do Compose a alcança);
- confere o segredo em tempo constante; sem gateway configurado ou com o segredo errado, 401;
- aceita `action=api` só com o usuário de serviço e o segredo (a API de controle, B7);
- aceita `action=read` só com `protocol=webrtc`, um token de leitura válido para aquele caminho, a transmissão aberta e
  ativa, a conta ativa e o titular ainda kendoca no dojo;
- recusa todo o resto com 401, inclusive publicar.

Nada do pedido vai para o log além do registro comum da requisição (sem query string, que leva o segredo).
"""

from __future__ import annotations

import hmac
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from senpai_backend.api.config import PREFIXO
from senpai_backend.dojos import contexto
from senpai_backend.midia import gateway, transmissoes
from senpai_backend.models.dominio import Transmissao, Usuario, VinculoDojo

router = APIRouter(prefix=f"{PREFIXO}/interno/gateway", include_in_schema=False)


def _permitido() -> Response:
    return Response(status_code=200)


def _recusado() -> Response:
    return Response(status_code=401)


class PedidoGateway(BaseModel):
    """O corpo que o MediaMTX envia; os campos que não usamos são ignorados."""

    model_config = ConfigDict(extra="ignore")

    user: str = ""
    password: str = ""
    token: str = ""
    action: str = ""
    path: str = ""
    protocol: str = ""


def _igual(recebido: str, esperado: str) -> bool:
    return hmac.compare_digest(recebido.encode(), esperado.encode())


def _leitura_permitida(app: Any, leitura: gateway.Leitura, agora: datetime) -> bool:
    """A transmissão continua aberta e ativa, e o titular continua com a conta ativa e o vínculo de kendoca."""
    if app.state.sessoes is None:
        return False
    with app.state.sessoes() as db:
        contexto.declarar_usuario(db, leitura.usuario_id)
        usuario = db.get(Usuario, leitura.usuario_id)
        if usuario is None or usuario.situacao != "ativa":
            return False
        vinculo = db.scalar(
            select(VinculoDojo.id).where(
                VinculoDojo.usuario_id == leitura.usuario_id,
                VinculoDojo.dojo_id == leitura.dojo_id,
                VinculoDojo.papel == "kendoca",
                VinculoDojo.situacao == "ativo",
            )
        )
        if vinculo is None:
            return False
        contexto.declarar_dojo(db, leitura.dojo_id)
        transmissao = db.get(Transmissao, leitura.transmissao_id)
        return (
            transmissao is not None
            and transmissao.dojo_id == leitura.dojo_id
            and transmissao.criada_por == leitura.usuario_id
            and transmissao.situacao == "aberta"
            and transmissao.atualizada_em >= agora - transmissoes.INATIVIDADE
        )


@router.post("/autorizar")
def autorizar(request: Request, pedido: PedidoGateway, chave: str = Query("", max_length=256)) -> Response:
    app = request.app
    config = app.state.config.gateway
    if config is None or not _igual(chave, config.segredo):
        return _recusado()
    if pedido.action == "api":
        servico = _igual(pedido.user, gateway.USUARIO_SERVICO) and _igual(pedido.password, config.segredo)
        return _permitido() if servico else _recusado()
    if pedido.action != "read" or pedido.protocol != "webrtc" or app.state.config.identidade is None:
        return _recusado()
    agora = app.state.relogio()
    leitura = gateway.conferir_token(app.state.config.identidade.chaves.assinar_gateway, pedido.token, agora)
    if leitura is None or leitura.caminho != pedido.path:
        return _recusado()
    caminho = gateway.ler_caminho(pedido.path)
    if caminho is None or caminho.transmissao_id != leitura.transmissao_id or caminho.expira <= agora:
        return _recusado()
    return _permitido() if _leitura_permitida(app, leitura, agora) else _recusado()
