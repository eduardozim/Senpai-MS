"""Transmissão ao vivo dos keypoints de cada câmera (F08-06a, #223; decisões L3 a L8).

**HTTP**, com as regras das rotas de sessões (só o titular da sessão, com vínculo de kendoca):

- `POST /dojos/{id}/sessoes/{id}/transmissoes` abre uma transmissão (até 4 abertas por sessão; exige os pesos
  configurados e o consentimento de serviço vigente);
- `GET /dojos/{id}/transmissoes/{id}` mostra a situação e as métricas (L7);
- `POST /dojos/{id}/transmissoes/{id}/cancelar` cancela e apaga os quadros, quando o WebSocket não está à mão.
- `PUT /dojos/{id}/transmissoes/{id}/fonte-rtsp` põe ou troca o endereço RTSP do celular no gateway e devolve o
  endereço WHEP e o token de leitura; `POST .../fonte-rtsp/token` renova o token; `DELETE .../fonte-rtsp` tira a
  fonte (F08-08b, #233; ADR 0016, B3). O fim, o cancelamento e a falha também tiram a fonte; se o gateway não
  responder nessa hora, a limpeza (B8) a apaga depois. O endereço nunca volta numa resposta. No lugar do endereço, o
  `PUT` aceita `camera_id`, um celular anunciado na própria conta (F08-08f, #256; `rotas.cameras`): câmera de outra
  conta, desligada ou vencida, 404; pausada ou já em outra luta, 409. Se esse celular voltar de uma queda com outro IP,
  a renovação do token põe o endereço novo no mesmo caminho (CC2).

**WebSocket** `/api/v1/ws/transmissoes/{id}?dojo_id=...`, com a entrada de `/api/v1/ws`: `Origin` permitido (senão
4403) e sessão completa pelo cookie (senão 4401); transmissão alheia ou de outro dojo, 4403; sem banco, identidade ou
armazenamento, 4503. Transmissão já encerrada: aceita, avisa com `{"tipo": "erro", "codigo": "transmissao-encerrada"}`
e fecha com 4409. Cada mensagem autentica de novo e ocupa uma vaga do limite de admissão; sem vaga, a resposta é
`{"tipo": "erro", "codigo": "servidor-ocupado"}`, e o cliente reenvia.

Mensagens do cliente (JSON):

- `{"tipo": "relogio", "cliente_ms": t0}` → `{"tipo": "relogio", "cliente_ms": t0, "servidor_ms": ts}`: a troca de
  relógio (L5), sem banco;
- `{"tipo": "retomar"}` → `{"tipo": "estado", ...}`, o mesmo que chega ao conectar: o último quadro aceito, para o
  cliente reenviar o resto (L3);
- `{"tipo": "lote", "numero": n, "quadros": [...], "capturados_ms": [...], "descartados": d, "pulados": p}` →
  `{"tipo": "confirmado", "numero": n, "quadros": ..., "ultimo_quadro": ...}`. Até 300 quadros `pose.v1`, com o
  instante da captura de cada um no relógio do servidor; `descartados` e `pulados` são os contadores do navegador desde
  o início (L7). Quadro já aceito é ignorado;
- `{"tipo": "fim", "video_id": ...}` → `{"tipo": "concluida", "pose_id": ...}` e fecha com 1000. O vídeo, opcional,
  é o gravado junto (L6), da mesma sessão, pendente ou disponível;
- `{"tipo": "cancelar"}` → `{"tipo": "cancelada"}` e fecha com 1000.

Erros: `{"tipo": "erro", "codigo": ..., "motivo": ..., "quadro": ...}`. Mensagem fora do formato
(`mensagem-invalida`) e erro do vídeo no fim não encerram nada. Quadro inválido ou limite passado encerra a transmissão
como `falhou` e fecha com 4409. Dez minutos sem mensagem fecham a conexão com 4408.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from typing import Annotated, Any, Literal, TypeVar

import anyio
import anyio.to_thread
from fastapi import APIRouter, Depends, Query, Request, Response, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field, TypeAdapter, ValidationError, model_validator
from starlette.applications import Starlette

from senpai_backend.api import logs
from senpai_backend.api.admissao import ServidorOcupado
from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import COOKIE, Autenticado, ServicoTransmissoes, SessaoDb, conferir_origem
from senpai_backend.api.erros import documentar
from senpai_backend.api.rotas import cameras as rotas_cameras
from senpai_backend.api.rotas.sessoes import erros_midia
from senpai_backend.api.rotas.ws import INDISPONIVEL, NAO_AUTENTICADO, RECUSADO
from senpai_backend.dojos import contexto
from senpai_backend.dojos.erros import ErroDojo
from senpai_backend.dojos.servico import Dojos
from senpai_backend.identidade.erros import ErroIdentidade
from senpai_backend.identidade.servico import Identidade
from senpai_backend.midia import cameras, gateway, transmissoes
from senpai_backend.midia.erros import ErroMidia
from senpai_backend.midia.transmissoes import FalhaTransmissao, Lote, Transmissoes
from senpai_backend.models.dominio import Transmissao

router = APIRouter(prefix=f"{PREFIXO}/dojos", tags=["transmissoes"], dependencies=[Depends(conferir_origem)])
ws_router = APIRouter()

INATIVIDADE = transmissoes.INATIVIDADE.total_seconds()
ENCERRADA = 4409
INATIVA = 4408
_CONTADOR_MAXIMO = 2**31 - 1

Situacao = Literal["aberta", "concluida", "cancelada", "abandonada", "falhou"]


class MetricasSaida(BaseModel):
    """Métricas da câmera (L7), no relógio do servidor; nenhuma imagem."""

    recebidos: int = Field(description="Quadros aceitos")
    descartados: int = Field(description="Quadros descartados pelo buffer do navegador")
    pulados: int = Field(description="Quadros que o motor de pose pulou")
    reconexoes: int
    latencia_p50_ms: float | None = Field(description="Latência da captura à chegada, mediana, em faixas de 10 ms")
    latencia_p95_ms: float | None = Field(description="Latência da captura à chegada, percentil 95")
    fps: float | None = Field(description="Quadros por segundo, pelos `timestamp_ms` recebidos")


class TransmissaoSaida(BaseModel):
    id: uuid.UUID
    sessao_id: uuid.UUID
    situacao: Situacao
    erro: str | None = Field(description="Código da falha, se falhou")
    video_id: uuid.UUID | None = Field(description="Vídeo gravado junto, dito no fim (L6)")
    pose_id: uuid.UUID | None = Field(description="Keypoints criados no fim")
    ultimo_quadro: int | None = Field(description="`frame_index` do último quadro aceito")
    inicio_em: datetime | None = Field(description="Instante do `timestamp_ms` zero da câmera, no relógio do servidor")
    metricas: MetricasSaida
    criada_em: datetime
    atualizada_em: datetime
    encerrada_em: datetime | None


def transmissao_saida(transmissao: Transmissao) -> TransmissaoSaida:
    m = transmissoes.metricas(transmissao)
    return TransmissaoSaida(
        id=transmissao.id,
        sessao_id=transmissao.sessao_id,
        situacao=transmissao.situacao,  # type: ignore[arg-type]
        erro=transmissao.erro,
        video_id=transmissao.video_id,
        pose_id=transmissao.pose_id,
        ultimo_quadro=transmissao.ultimo_quadro,
        inicio_em=transmissao.inicio_em,
        metricas=MetricasSaida(
            recebidos=m.recebidos,
            descartados=m.descartados,
            pulados=m.pulados,
            reconexoes=m.reconexoes,
            latencia_p50_ms=m.latencia_p50_ms,
            latencia_p95_ms=m.latencia_p95_ms,
            fps=m.fps,
        ),
        criada_em=transmissao.criada_em,
        atualizada_em=transmissao.atualizada_em,
        encerrada_em=transmissao.encerrada_em,
    )


# --- HTTP ------------------------------------------------------------------------------------------------------------


@router.post(
    "/{dojo_id}/sessoes/{sessao_id}/transmissoes",
    status_code=201,
    summary=(
        "Abre a transmissão ao vivo dos keypoints de uma câmera (só o titular; até 4 abertas por sessão); exige o "
        "consentimento de serviço vigente"
    ),
    responses=erros_midia(
        documentar(403, "sem-permissao", "consentimento-ausente", "conta-suspensa", "origem-recusada"),
        documentar(409, "limite-transmissoes"),
        documentar(422, "entrada-invalida"),
        indisponivel=("pose-nao-configurada",),
    ),
)
def abrir_transmissao(dojo_id: uuid.UUID, sessao_id: uuid.UUID, servico: ServicoTransmissoes) -> TransmissaoSaida:
    return transmissao_saida(servico.abrir_transmissao(dojo_id, sessao_id))


@router.get(
    "/{dojo_id}/transmissoes/{transmissao_id}",
    summary="A própria transmissão ao vivo, com a situação e as métricas",
    responses=erros_midia(documentar(422, "entrada-invalida")),
)
def ver_transmissao(dojo_id: uuid.UUID, transmissao_id: uuid.UUID, servico: ServicoTransmissoes) -> TransmissaoSaida:
    return transmissao_saida(servico.ver_transmissao(dojo_id, transmissao_id))


def soltar_fonte(app: Starlette, transmissao_id: uuid.UUID) -> None:
    """Tira a fonte RTSP da transmissão encerrada, se houver gateway. Falha do gateway: só um evento no log (B8)."""
    app.state.cameras.soltar(transmissao_id)
    if app.state.gateway is None:
        return
    try:
        gateway.soltar(app.state.gateway, transmissao_id)
    except gateway.GatewayIndisponivel:
        logs.evento("gateway-indisponivel", acao="soltar")


@router.post(
    "/{dojo_id}/transmissoes/{transmissao_id}/cancelar",
    summary="Cancela a própria transmissão aberta e apaga os quadros recebidos",
    responses=erros_midia(documentar(409, "transmissao-encerrada"), documentar(422, "entrada-invalida")),
)
def cancelar_transmissao(
    dojo_id: uuid.UUID, transmissao_id: uuid.UUID, request: Request, servico: ServicoTransmissoes
) -> TransmissaoSaida:
    saida = transmissao_saida(servico.cancelar_transmissao(dojo_id, transmissao_id))
    soltar_fonte(request.app, transmissao_id)
    return saida


# --- Fonte RTSP pelo gateway (F08-08b, #233) --------------------------------------------------------------------------


class FonteRtsp(BaseModel):
    """O endereço de uma câmera, ou um celular anunciado na própria conta: um dos dois."""

    endereco: str | None = Field(
        default=None,
        min_length=1,
        max_length=gateway.ENDERECO_MAXIMO,
        description=(
            "`rtsp://usuario:senha@IP:porta/caminho`, com o IP numa das redes permitidas; numa câmera sem usuário e "
            "senha, `rtsp://IP:porta/caminho`. Só um dos dois é recusado. Nunca é devolvido nem guardado"
        ),
    )
    camera_id: uuid.UUID | None = Field(
        default=None, description="No lugar do endereço: um celular de `GET /api/v1/me/cameras`"
    )

    @model_validator(mode="after")
    def _um_dos_dois(self) -> FonteRtsp:
        if (self.endereco is None) == (self.camera_id is None):
            raise ValueError("informe o endereço ou a câmera")
        return self


class TokenFonteSaida(BaseModel):
    token: str = Field(description="Token de leitura do WHEP, para `Authorization: Bearer`; não é guardado (B5)")
    token_expira_em: datetime


class FonteRtspSaida(TokenFonteSaida):
    whep_url: str = Field(description="Endereço WHEP do vídeo da fonte no gateway")
    fonte_expira_em: datetime = Field(description="Depois disso (2 h), o gateway apaga a fonte; cadastre de novo")


def _gateway(request: Request) -> tuple[gateway.Gateway, gateway.ConfigGateway]:
    cliente, config = request.app.state.gateway, request.app.state.config.gateway
    if cliente is None or config is None:
        raise ErroMidia("gateway-indisponivel")
    return cliente, config


def _vigente(cliente: gateway.Gateway, transmissao: Transmissao, agora: datetime) -> list[gateway.Caminho]:
    try:
        return [c for c in gateway.caminhos_da(cliente, transmissao.id) if c.expira > agora]
    except gateway.GatewayIndisponivel:
        raise ErroMidia("gateway-indisponivel") from None


def _token(request: Request, transmissao: Transmissao, caminho: gateway.Caminho) -> TokenFonteSaida:
    expira = min(request.app.state.relogio() + gateway.VALIDADE_TOKEN, caminho.expira)
    leitura = gateway.Leitura(transmissao.id, transmissao.dojo_id, transmissao.criada_por, caminho.nome, expira)
    assinar = request.app.state.config.identidade.chaves.assinar_gateway
    return TokenFonteSaida(token=gateway.emitir_token(assinar, leitura), token_expira_em=expira)


def _da_conta(request: Request, db: SessaoDb, auth: Autenticado, camera_id: uuid.UUID, transmissao: Transmissao) -> str:
    """O endereço do celular anunciado, que a transmissão passa a segurar (CC3: pausado não entra)."""
    camera = next((c for c in rotas_cameras.vigentes(request, db, auth.usuario.id) if c.id == camera_id), None)
    if camera is None:
        raise ErroMidia("nao-encontrado")
    if camera.estado == "pausada":
        raise ErroMidia("camera-pausada")
    registro: cameras.Cameras = request.app.state.cameras
    anterior = registro.uso(auth.usuario.id, camera_id)
    vivo = rotas_cameras.em_uso(request, db, auth.usuario.id, camera_id)
    contexto.declarar_dojo(db, transmissao.dojo_id)
    if vivo is not None and vivo.transmissao_id != transmissao.id:
        raise ErroMidia("camera-em-uso")
    uso = cameras.Uso(transmissao.id, transmissao.dojo_id, auth.usuario.id, camera_id, camera.endereco)
    registro.usar(uso, anterior)
    return camera.endereco


def _seguir_ip_novo(
    request: Request, db: SessaoDb, cliente: gateway.Gateway, transmissao: Transmissao, caminho: gateway.Caminho
) -> None:
    """CC2: o celular da conta voltou com outro IP; o mesmo caminho recebe o endereço novo."""
    registro: cameras.Cameras = request.app.state.cameras
    uso = registro.uso_da_transmissao(transmissao.id)
    if uso is None:
        return
    camera = next((c for c in rotas_cameras.vigentes(request, db, uso.usuario_id) if c.id == uso.camera_id), None)
    if camera is None or camera.estado == "pausada" or camera.endereco == uso.endereco:
        return
    try:
        cliente.colocar(caminho.nome, camera.endereco)
    except gateway.GatewayIndisponivel:
        raise ErroMidia("gateway-indisponivel") from None
    registro.usar(replace(uso, endereco=camera.endereco), uso)


_RESPOSTAS_FONTE = erros_midia(
    documentar(409, "transmissao-encerrada"),
    documentar(422, "entrada-invalida"),
    indisponivel=("gateway-indisponivel",),
)


@router.put(
    "/{dojo_id}/transmissoes/{transmissao_id}/fonte-rtsp",
    summary=(
        "Põe ou troca o endereço RTSP do celular (ou da câmera IP) na própria transmissão aberta; o gateway repassa o "
        "vídeo por WebRTC, e a pose continua no navegador"
    ),
    responses=erros_midia(
        documentar(409, "transmissao-encerrada", "camera-pausada", "camera-em-uso"),
        documentar(422, "endereco-recusado", "entrada-invalida"),
        indisponivel=("gateway-indisponivel",),
    ),
)
def por_fonte_rtsp(
    dojo_id: uuid.UUID,
    transmissao_id: uuid.UUID,
    corpo: FonteRtsp,
    request: Request,
    servico: ServicoTransmissoes,
    auth: Autenticado,
    db: SessaoDb,
) -> FonteRtspSaida:
    cliente, config = _gateway(request)
    if corpo.camera_id is not None:
        # As regras da transmissão vêm antes: só o titular, no próprio dojo, chega a ocupar a câmera.
        transmissao = servico.aberta_para_fonte(dojo_id, transmissao_id, auditar=False)
        endereco = _da_conta(request, db, auth, corpo.camera_id, transmissao)
    else:
        assert corpo.endereco is not None  # conferido no modelo
        try:
            endereco = gateway.validar_endereco(corpo.endereco, config.redes)
        except gateway.EnderecoRecusado:
            raise ErroMidia("endereco-recusado") from None
    transmissao = servico.aberta_para_fonte(dojo_id, transmissao_id, auditar=True)
    if corpo.camera_id is None:
        request.app.state.cameras.soltar(transmissao.id)
    agora = request.app.state.relogio()
    vigentes = _vigente(cliente, transmissao, agora)
    caminho = (
        vigentes[0]
        if vigentes
        else gateway.ler_caminho(gateway.nome_caminho(transmissao.id, agora + gateway.VALIDADE_CAMINHO))
    )
    assert caminho is not None  # o nome acabou de ser montado
    try:
        cliente.colocar(caminho.nome, endereco)
        for antigo in vigentes[1:]:
            cliente.apagar(antigo.nome)
    except gateway.GatewayIndisponivel:
        raise ErroMidia("gateway-indisponivel") from None
    token = _token(request, transmissao, caminho)
    return FonteRtspSaida(
        token=token.token,
        token_expira_em=token.token_expira_em,
        whep_url=f"{config.whep}/{caminho.nome}/whep",
        fonte_expira_em=caminho.expira,
    )


@router.post(
    "/{dojo_id}/transmissoes/{transmissao_id}/fonte-rtsp/token",
    summary="Renova o token de leitura da fonte RTSP da própria transmissão aberta (para reconectar o WHEP)",
    responses=erros_midia(
        documentar(409, "transmissao-encerrada", "fonte-ausente"),
        documentar(422, "entrada-invalida"),
        indisponivel=("gateway-indisponivel",),
    ),
)
def renovar_token_fonte(
    dojo_id: uuid.UUID, transmissao_id: uuid.UUID, request: Request, servico: ServicoTransmissoes, db: SessaoDb
) -> TokenFonteSaida:
    cliente, _ = _gateway(request)
    transmissao = servico.aberta_para_fonte(dojo_id, transmissao_id, auditar=False)
    vigentes = _vigente(cliente, transmissao, request.app.state.relogio())
    if not vigentes:
        raise ErroMidia("fonte-ausente")
    _seguir_ip_novo(request, db, cliente, transmissao, vigentes[0])
    return _token(request, transmissao, vigentes[0])


@router.delete(
    "/{dojo_id}/transmissoes/{transmissao_id}/fonte-rtsp",
    status_code=204,
    summary="Tira a fonte RTSP da própria transmissão aberta; o gateway para de puxar o vídeo do celular",
    responses=_RESPOSTAS_FONTE,
)
def tirar_fonte_rtsp(
    dojo_id: uuid.UUID, transmissao_id: uuid.UUID, request: Request, servico: ServicoTransmissoes
) -> Response:
    cliente, _ = _gateway(request)
    servico.aberta_para_fonte(dojo_id, transmissao_id, auditar=False)
    request.app.state.cameras.soltar(transmissao_id)
    try:
        gateway.soltar(cliente, transmissao_id)
    except gateway.GatewayIndisponivel:
        raise ErroMidia("gateway-indisponivel") from None
    return Response(status_code=204)


# --- WebSocket -------------------------------------------------------------------------------------------------------

Contador = Annotated[int, Field(strict=True, ge=0, le=_CONTADOR_MAXIMO)]


class _Relogio(BaseModel):
    tipo: Literal["relogio"]
    cliente_ms: float = Field(allow_inf_nan=False)


class _Retomar(BaseModel):
    tipo: Literal["retomar"]


class _Lote(BaseModel):
    tipo: Literal["lote"]
    numero: Contador
    quadros: list[Any] = Field(max_length=transmissoes.LOTE_MAXIMO)
    capturados_ms: list[Annotated[int, Field(strict=True)]]
    descartados: Contador = 0
    pulados: Contador = 0

    @model_validator(mode="after")
    def _um_instante_por_quadro(self) -> _Lote:
        if len(self.capturados_ms) != len(self.quadros):
            raise ValueError("um instante por quadro")
        if not all(transmissoes.instante_valido(t) for t in self.capturados_ms):
            raise ValueError("instante fora do intervalo")
        return self


class _Fim(BaseModel):
    tipo: Literal["fim"]
    video_id: uuid.UUID | None = None


class _Cancelar(BaseModel):
    tipo: Literal["cancelar"]


_Mensagem = Annotated[_Relogio | _Retomar | _Lote | _Fim | _Cancelar, Field(discriminator="tipo")]
_MENSAGEM: TypeAdapter[_Relogio | _Retomar | _Lote | _Fim | _Cancelar] = TypeAdapter(_Mensagem)


def _recusar_constante(_nome: str) -> float:
    raise ValueError("NaN e Infinity não são JSON")


def _ler(texto: str) -> _Relogio | _Retomar | _Lote | _Fim | _Cancelar | None:
    try:
        return _MENSAGEM.validate_python(json.loads(texto, parse_constant=_recusar_constante))
    except (ValueError, ValidationError):
        return None


class _SessaoEncerrada(Exception):
    pass


T = TypeVar("T")


def _executar(app: Starlette, token: str | None, operacao: Callable[[Transmissoes], T]) -> T:
    """Autentica de novo e roda a operação numa transação, com commit no fim. Sessão inválida: `_SessaoEncerrada`."""
    config = app.state.config.identidade
    with app.state.sessoes() as db:
        identidade = Identidade(db, config, app.state.email, app.state.relogio)
        try:
            auth = identidade.autenticar(token)
        except ErroIdentidade:
            raise _SessaoEncerrada from None
        contexto.declarar_usuario(db, auth.usuario.id)
        dojos = Dojos(db, auth, app.state.email, config.app_url, app.state.relogio)
        servico = Transmissoes(
            db, dojos, app.state.armazenamento, app.state.urls, app.state.config.midia, app.state.relogio
        )
        resultado = operacao(servico)
        db.commit()
        return resultado


def _estado(transmissao: Transmissao) -> dict[str, Any]:
    return {
        "tipo": "estado",
        "transmissao_id": str(transmissao.id),
        "situacao": transmissao.situacao,
        "quadros": transmissao.quadros,
        "ultimo_quadro": transmissao.ultimo_quadro,
    }


def _erro(erro: ErroMidia | ErroDojo | str) -> dict[str, Any]:
    if isinstance(erro, str):
        return {"tipo": "erro", "codigo": erro}
    mensagem: dict[str, Any] = {"tipo": "erro", "codigo": erro.codigo}
    if isinstance(erro, ErroMidia):
        if erro.motivo is not None:
            mensagem["motivo"] = erro.motivo
        if erro.quadro is not None:
            mensagem["quadro"] = erro.quadro
    return mensagem


def _ms(app: Starlette) -> int:
    instante: datetime = app.state.relogio()
    return int(instante.timestamp() * 1000)


def _operacao(
    pedido: _Retomar | _Lote | _Fim | _Cancelar, dojo_id: uuid.UUID, transmissao_id: uuid.UUID, chegada_ms: int
) -> Callable[[Transmissoes], dict[str, Any]]:
    def executar(servico: Transmissoes) -> dict[str, Any]:
        if isinstance(pedido, _Retomar):
            return _estado(servico.retomar(dojo_id, transmissao_id))
        if isinstance(pedido, _Lote):
            lote = Lote(pedido.quadros, pedido.capturados_ms, pedido.descartados, pedido.pulados)
            t = servico.receber_lote(dojo_id, transmissao_id, lote, chegada_ms)
            return {
                "tipo": "confirmado",
                "numero": pedido.numero,
                "quadros": t.quadros,
                "ultimo_quadro": t.ultimo_quadro,
            }
        if isinstance(pedido, _Fim):
            t = servico.concluir_transmissao(dojo_id, transmissao_id, pedido.video_id)
            return {"tipo": "concluida", "pose_id": str(t.pose_id)}
        servico.cancelar_transmissao(dojo_id, transmissao_id)
        return {"tipo": "cancelada"}

    return executar


@ws_router.websocket(f"{PREFIXO}/ws/transmissoes/{{transmissao_id}}")
async def transmitir(
    websocket: WebSocket,
    transmissao_id: uuid.UUID,
    dojo_id: Annotated[uuid.UUID, Query(description="Dojo da transmissão")],
) -> None:
    app = websocket.app
    origem = websocket.headers.get("origin")
    if origem is None or origem.rstrip("/") not in app.state.config.origens:
        await websocket.close(code=RECUSADO)
        return
    if app.state.sessoes is None or app.state.config.identidade is None or app.state.armazenamento is None:
        await websocket.close(code=INDISPONIVEL)
        return
    token = websocket.cookies.get(COOKIE)

    async def executar(operacao: Callable[[Transmissoes], dict[str, Any]]) -> dict[str, Any]:
        async with app.state.admissao.vaga():
            return await anyio.to_thread.run_sync(_executar, app, token, operacao)

    try:
        estado = await executar(lambda servico: _estado(servico.conectar(dojo_id, transmissao_id)))
    except _SessaoEncerrada:
        await websocket.close(code=NAO_AUTENTICADO)
        return
    except ServidorOcupado:
        await websocket.close(code=INDISPONIVEL)
        return
    except FalhaTransmissao as erro:
        await anyio.to_thread.run_sync(soltar_fonte, app, transmissao_id)
        await websocket.accept()
        await websocket.send_json(_erro(erro))
        await websocket.close(code=ENCERRADA)
        return
    except ErroDojo:
        await websocket.close(code=RECUSADO)
        return
    await websocket.accept()
    await websocket.send_json(estado)

    try:
        while True:
            texto = None
            with anyio.move_on_after(app.state.ws_inatividade):
                texto = await websocket.receive_text()
            if texto is None:
                await websocket.close(code=INATIVA)
                return
            pedido = _ler(texto)
            if pedido is None:
                await websocket.send_json(_erro("mensagem-invalida"))
                continue
            if isinstance(pedido, _Relogio):
                await websocket.send_json({"tipo": "relogio", "cliente_ms": pedido.cliente_ms, "servidor_ms": _ms(app)})
                continue
            try:
                resposta = await executar(_operacao(pedido, dojo_id, transmissao_id, _ms(app)))
            except _SessaoEncerrada:
                await websocket.close(code=NAO_AUTENTICADO)
                return
            except ServidorOcupado:
                await websocket.send_json(_erro("servidor-ocupado"))
                continue
            except FalhaTransmissao as erro:
                await anyio.to_thread.run_sync(soltar_fonte, app, transmissao_id)
                await websocket.send_json(_erro(erro))
                await websocket.close(code=ENCERRADA)
                return
            except (ErroMidia, ErroDojo) as erro:
                # Só o vídeo do fim chega aqui (ou os pesos, se a configuração mudou): a transmissão continua aberta.
                await websocket.send_json(_erro(erro))
                continue
            if resposta["tipo"] in ("concluida", "cancelada"):
                await anyio.to_thread.run_sync(soltar_fonte, app, transmissao_id)
            await websocket.send_json(resposta)
            if resposta["tipo"] in ("concluida", "cancelada"):
                await websocket.close()
                return
    except WebSocketDisconnect:
        return
