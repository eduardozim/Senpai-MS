"""Celulares da própria conta como câmera da luta ao vivo (F08-08f, #256; ADR 0011 e ADR 0016, adendos).

- `PUT /api/v1/me/cameras/{camera_id}`: o app anuncia ou renova a câmera, com o nome, o estado, o IP e a porta (CC1). O
  caminho é sempre `/live`, sem usuário e senha. A renovação conta como uso da sessão do app (P3).
- `DELETE /api/v1/me/cameras/{camera_id}`: a câmera foi desligada.
- `GET /api/v1/me/cameras`: as câmeras da própria conta, **sem o endereço**.

Anunciar e desligar são só do app: exigem `SENPAI_API_CLIENTE_MOBILE=1` e o cabeçalho do cliente; fora disso, 403
`so-no-app`. A câmera sai da lista se o app parar de renovar ou se a sessão dele acabar. Sem o gateway, 503; a lista,
com o modo móvel desligado, também (`app-desligado`), para a tela não oferecer o que não funciona (F08-08g, #258).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import AfterValidator, BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import Autenticado, SessaoDb, cliente_mobile, conferir_origem
from senpai_backend.api.erros import documentar
from senpai_backend.dojos import contexto
from senpai_backend.midia import cameras, gateway
from senpai_backend.midia.erros import ErroMidia
from senpai_backend.models.dominio import Transmissao
from senpai_backend.models.identidade import SessaoUsuario

router = APIRouter(prefix=f"{PREFIXO}/me/cameras", tags=["cameras"], dependencies=[Depends(conferir_origem)])

CAMINHO_DO_APP = "/live"


def _nome(texto: str) -> str:
    limpo = " ".join(texto.split())
    if not limpo or not limpo.isprintable():
        raise ValueError("nome inválido")
    return limpo


class AnuncioCamera(BaseModel):
    nome: Annotated[str, Field(min_length=1, max_length=40), AfterValidator(_nome)] = Field(
        description="O nome do aparelho, escolhido pela pessoa; o padrão do app é o modelo"
    )
    estado: Literal["pronta", "pausada"] = Field(description="`pausada`: o app saiu da tela da câmera")
    ip: str = Field(min_length=7, max_length=15, description="IPv4 do celular na rede local; nunca é devolvido")
    porta: int = Field(ge=gateway.PORTA_MINIMA, le=65535, description="Porta do servidor RTSP do app")


class AnuncioSaida(BaseModel):
    renovar_em_s: int = Field(description="O app anuncia de novo depois deste tempo")
    expira_em: datetime = Field(description="Sem renovação até aqui, a câmera sai da lista")
    em_uso: bool = Field(description="A câmera está numa luta ao vivo")


class CameraSaida(BaseModel):
    id: uuid.UUID
    nome: str
    estado: Literal["pronta", "pausada"]
    em_uso: bool


_ERROS = documentar(401, "nao-autenticado", "sessao-expirada") | documentar(
    503, "identidade-nao-configurada", "banco-nao-configurado", "gateway-indisponivel"
)
_ERROS_DO_APP = _ERROS | documentar(403, "so-no-app", "conta-suspensa", "origem-recusada")


def _so_no_app(request: Request, _: Autenticado) -> None:
    """Depois da autenticação: sem sessão, a resposta continua 401."""
    if not cliente_mobile(request):
        raise ErroMidia("so-no-app")


def _config(request: Request) -> gateway.ConfigGateway:
    config: gateway.ConfigGateway | None = request.app.state.config.gateway
    if config is None or request.app.state.gateway is None:
        raise ErroMidia("gateway-indisponivel")
    return config


def vigentes(request: Request, db: Session, usuario_id: uuid.UUID) -> list[cameras.Camera]:
    """As câmeras anunciadas da conta cuja sessão do app continua ativa."""
    agora = request.app.state.relogio()
    minhas = request.app.state.cameras.da_conta(usuario_id, agora)
    if not minhas:
        return []
    ativas = set(
        db.scalars(
            select(SessaoUsuario.id).where(
                SessaoUsuario.id.in_({c.sessao_id for c in minhas}),
                SessaoUsuario.usuario_id == usuario_id,
                SessaoUsuario.estado == "ativa",
                SessaoUsuario.revogada_em.is_(None),
                SessaoUsuario.expira_em > agora,
                SessaoUsuario.ultimo_uso_em > agora - request.app.state.config.identidade.inatividade,
            )
        )
    )
    return [c for c in minhas if c.sessao_id in ativas]


def em_uso(request: Request, db: Session, usuario_id: uuid.UUID, camera_id: uuid.UUID) -> cameras.Uso | None:
    """O uso da câmera por uma transmissão ainda viva. Muda o dojo do RLS: quem chama declara o seu depois."""
    uso: cameras.Uso | None = request.app.state.cameras.uso(usuario_id, camera_id)
    if uso is None:
        return None
    contexto.declarar_dojo(db, uso.dojo_id)
    viva = db.scalar(
        select(Transmissao.id).where(
            Transmissao.id == uso.transmissao_id,
            Transmissao.situacao == "aberta",
            Transmissao.atualizada_em >= request.app.state.relogio() - cameras.USO_PARADO,
        )
    )
    return None if viva is None else uso


@router.put(
    "/{camera_id}",
    summary="O app anuncia ou renova o celular como câmera da própria conta; o endereço fica só na memória da API",
    dependencies=[Depends(_so_no_app)],
    responses=_ERROS_DO_APP
    | documentar(409, "limite-cameras")
    | documentar(422, "endereco-recusado", "entrada-invalida"),
)
def anunciar(
    camera_id: uuid.UUID, corpo: AnuncioCamera, request: Request, auth: Autenticado, db: SessaoDb
) -> AnuncioSaida:
    config = _config(request)
    try:
        endereco = gateway.validar_endereco(f"rtsp://{corpo.ip}:{corpo.porta}{CAMINHO_DO_APP}", config.redes)
    except gateway.EnderecoRecusado:
        raise ErroMidia("endereco-recusado") from None
    agora = request.app.state.relogio()
    expira = agora + cameras.VALIDADE
    camera = cameras.Camera(camera_id, auth.usuario.id, auth.sessao.id, corpo.nome, corpo.estado, endereco, expira)
    request.app.state.cameras.anunciar(camera, agora)
    return AnuncioSaida(
        renovar_em_s=int(cameras.RENOVAR.total_seconds()),
        expira_em=expira,
        em_uso=em_uso(request, db, auth.usuario.id, camera_id) is not None,
    )


@router.delete(
    "/{camera_id}",
    status_code=204,
    summary="O app avisa que a câmera foi desligada; ela sai da lista",
    dependencies=[Depends(_so_no_app)],
    responses=_ERROS_DO_APP | documentar(422, "entrada-invalida"),
)
def desligar(camera_id: uuid.UUID, request: Request, auth: Autenticado) -> Response:
    request.app.state.cameras.desligar(auth.usuario.id, camera_id)
    return Response(status_code=204)


@router.get(
    "",
    summary="Os celulares anunciados na própria conta, prontos ou pausados, sem o endereço",
    responses=_ERROS
    | documentar(403, "conta-suspensa")
    | documentar(503, "identidade-nao-configurada", "banco-nao-configurado", "gateway-indisponivel", "app-desligado"),
)
def listar(request: Request, auth: Autenticado, db: SessaoDb) -> list[CameraSaida]:
    _config(request)
    if not request.app.state.config.cliente_mobile:
        raise ErroMidia("app-desligado")
    usuario = auth.usuario.id
    return [
        CameraSaida(id=c.id, nome=c.nome, estado=c.estado, em_uso=em_uso(request, db, usuario, c.id) is not None)
        for c in vigentes(request, db, usuario)
    ]
