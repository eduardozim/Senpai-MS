"""Progresso das tarefas por WebSocket, `/api/v1/ws` (F06-06, #114; decisão S6).

- **Entrada:** o `Origin` precisa estar em `SENPAI_API_ORIGENS`, e o cookie de sessão precisa ser de uma sessão
  completa (com MFA). Senão, a rota fecha antes de aceitar, com 4403 (origem) ou 4401 (sessão); sem banco ou sem
  identidade configurados, 4503. Pelo uvicorn, o cliente vê a recusa do handshake como HTTP 403, sem o código; os
  códigos aparecem no ASGI (e nos testes). Depois de aceita, a sessão revogada fecha a conexão com 4401.
- **Assinatura:** o cliente manda `{"assinar": {"dojo_id": ..., "tarefa_id": ...}}`, até 20 tarefas. Cada uma passa
  pelas mesmas regras de `GET /dojos/{id}/tarefas/{id}`: tarefa alheia ou de outro dojo volta como
  `{"tipo": "erro", "tarefa_id": ..., "codigo": ...}` e gera `acesso.negado` na auditoria. `{"cancelar_assinatura":
  {"tarefa_id": ...}}` para de acompanhar.
- **Andamento:** a cada segundo (`INTERVALO`), enquanto houver assinaturas, o servidor autentica de novo (uma sessão
  revogada para na hora, com 4401), lê as tarefas e manda `{"tipo": "tarefa", "tarefa": {...}}` quando algo muda,
  no mesmo formato de `GET /dojos/{id}/tarefas/{id}`. Tarefa encerrada sai da lista depois da última mensagem.
- **Uma instância:** a consulta é feita por conexão, no banco; basta para o volume da F06. Cada consulta conta como
  uso da sessão, mas só enquanto há tarefas abertas assinadas.
- **Limite de admissão** (#131, decisão X4): cada consulta ocupa uma vaga do limite das requisições HTTP. Sem vaga
  na entrada, a rota fecha com 4503; durante o andamento, a consulta fica para o intervalo seguinte.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Sequence
from typing import Any

import anyio
import anyio.to_thread
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.applications import Starlette

from senpai_backend.analises.servico import Analises
from senpai_backend.api.admissao import ServidorOcupado
from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import COOKIE
from senpai_backend.api.rotas.analises import tarefa_saida
from senpai_backend.dojos import contexto
from senpai_backend.dojos.erros import ErroDojo
from senpai_backend.dojos.servico import Dojos
from senpai_backend.identidade.erros import ErroIdentidade
from senpai_backend.identidade.servico import Identidade
from senpai_backend.models.dominio import TASK_FINAL_STATES

router = APIRouter()

INTERVALO = 1.0
MAX_ASSINATURAS = 20
NAO_AUTENTICADO = 4401
RECUSADO = 4403
INDISPONIVEL = 4503


class _SessaoEncerrada(Exception):
    pass


def _consultar(app: Starlette, token: str | None, pares: Sequence[tuple[uuid.UUID, uuid.UUID]]) -> dict[uuid.UUID, Any]:
    """Autentica e lê cada tarefa com as regras das rotas. Sessão inválida: `_SessaoEncerrada`."""
    config = app.state.config.identidade
    with app.state.sessoes() as db:
        identidade = Identidade(db, config, app.state.email, app.state.relogio)
        try:
            auth = identidade.autenticar(token)
        except ErroIdentidade:
            raise _SessaoEncerrada from None
        contexto.declarar_usuario(db, auth.usuario.id)
        servico = Analises(db, Dojos(db, auth, app.state.email, config.app_url, app.state.relogio), app.state.relogio)
        resultado: dict[uuid.UUID, Any] = {}
        for dojo_id, tarefa_id in pares:
            try:
                resultado[tarefa_id] = tarefa_saida(servico.ver_tarefa(dojo_id, tarefa_id)).model_dump(mode="json")
            except ErroDojo as erro:
                resultado[tarefa_id] = erro.codigo
        db.commit()
        return resultado


def _assinatura(mensagem: str) -> tuple[str, uuid.UUID, uuid.UUID | None] | None:
    try:
        dados = json.loads(mensagem)
        if not isinstance(dados, dict) or len(dados) != 1:
            return None
        [(acao, corpo)] = dados.items()
        if acao == "assinar":
            return acao, uuid.UUID(corpo["tarefa_id"]), uuid.UUID(corpo["dojo_id"])
        if acao == "cancelar_assinatura":
            return acao, uuid.UUID(corpo["tarefa_id"]), None
    except (ValueError, TypeError, KeyError, AttributeError):
        return None
    return None


@router.websocket(f"{PREFIXO}/ws")
async def progresso(websocket: WebSocket) -> None:
    app = websocket.app
    origem = websocket.headers.get("origin")
    if origem is None or origem.rstrip("/") not in app.state.config.origens:
        await websocket.close(code=RECUSADO)
        return
    if app.state.sessoes is None or app.state.config.identidade is None:
        await websocket.close(code=INDISPONIVEL)
        return
    token = websocket.cookies.get(COOKIE)

    async def consultar(pares: Sequence[tuple[uuid.UUID, uuid.UUID]]) -> dict[uuid.UUID, Any]:
        async with app.state.admissao.vaga():
            return await anyio.to_thread.run_sync(_consultar, app, token, pares)

    try:
        await consultar(())
    except _SessaoEncerrada:
        await websocket.close(code=NAO_AUTENTICADO)
        return
    except ServidorOcupado:
        await websocket.close(code=INDISPONIVEL)
        return
    await websocket.accept()

    assinaturas: dict[uuid.UUID, uuid.UUID] = {}  # tarefa -> dojo
    enviados: dict[uuid.UUID, Any] = {}

    async def enviar(estados: dict[uuid.UUID, Any]) -> None:
        for tarefa_id, estado in estados.items():
            if isinstance(estado, str):
                assinaturas.pop(tarefa_id, None)
                await websocket.send_json({"tipo": "erro", "tarefa_id": str(tarefa_id), "codigo": estado})
                continue
            if enviados.get(tarefa_id) != estado:
                enviados[tarefa_id] = estado
                await websocket.send_json({"tipo": "tarefa", "tarefa": estado})
            if estado["situacao"] in TASK_FINAL_STATES:
                assinaturas.pop(tarefa_id, None)
                enviados.pop(tarefa_id, None)

    try:
        while True:
            mensagem = None
            with anyio.move_on_after(app.state.ws_intervalo):
                mensagem = await websocket.receive_text()
            novas: list[tuple[uuid.UUID, uuid.UUID]] = []
            if mensagem is not None:
                pedido = _assinatura(mensagem)
                if pedido is None:
                    await websocket.send_json({"tipo": "erro", "codigo": "mensagem-invalida"})
                elif pedido[0] == "cancelar_assinatura":
                    assinaturas.pop(pedido[1], None)
                    enviados.pop(pedido[1], None)
                elif pedido[1] not in assinaturas and len(assinaturas) >= MAX_ASSINATURAS:
                    await websocket.send_json({"tipo": "erro", "codigo": "assinaturas-demais"})
                else:
                    assert pedido[2] is not None
                    assinaturas[pedido[1]] = pedido[2]
                    enviados.pop(pedido[1], None)
                    novas.append((pedido[2], pedido[1]))
            pares = novas if mensagem is not None else [(d, t) for t, d in assinaturas.items()]
            if not pares:
                continue
            try:
                await enviar(await consultar(pares))
            except _SessaoEncerrada:
                await websocket.close(code=NAO_AUTENTICADO)
                return
            except ServidorOcupado:
                continue
    except WebSocketDisconnect:
        return
