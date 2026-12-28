"""Sessões, envio de vídeo e envio de keypoints em `/api/v1/dojos/{id}/sessoes` (F06-05, #112; R1, R3 e R7).

Todas as rotas exigem a sessão completa (com MFA) e um vínculo de kendoca no dojo; cada kendoca só vê as próprias
sessões. Dojo de que a pessoa não participa responde 404 (`nao-encontrado`); no próprio dojo, sessão de outra
pessoa ou sem o papel, 403 (`sem-permissao`).

A sessão aceita até 4 vídeos, na luta e no treino (F08-03, #211; D1, revista em #213): um vídeo a mais responde 409
`limite-videos`. Cada vídeo tem o seu deslocamento de sincronia em ms (II4).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field, StringConstraints, model_validator

from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import ServicoMidia, conferir_origem, corpo_em_trechos
from senpai_backend.api.erros import documentar
from senpai_backend.midia.erros import ErroMidia
from senpai_backend.midia.servico import UrlTemporaria
from senpai_backend.models.dominio import TERM_VERSION_MAX, VIDEO_OFFSET_MAX_MS, PoseRef, SessaoAnalise, Video

router = APIRouter(prefix=f"{PREFIXO}/dojos", tags=["sessoes"], dependencies=[Depends(conferir_origem)])

Sha256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
TipoMidia = Literal["video/mp4", "video/webm"]
NDJSON = "application/x-ndjson"
# Aka ou Shiro de verdade; nulo quer dizer "não sei" (#194).
Lado = Literal["AKA", "SHIRO"]
# Ajuste de sincronia do vídeo na sessão (F08-03, #211; II4): o instante t do vídeo vale t + deslocamento no relógio
# comum da sessão. Até 10 minutos para cada lado, com até 3 casas decimais.
Deslocamento = Annotated[
    Decimal,
    Field(
        ge=-VIDEO_OFFSET_MAX_MS,
        le=VIDEO_OFFSET_MAX_MS,
        max_digits=10,
        decimal_places=3,
        description="Deslocamento do vídeo no relógio comum da sessão, em ms",
    ),
]


def erros_midia(
    *itens: dict[int | str, dict[str, object]], indisponivel: tuple[str, ...] = ()
) -> dict[int | str, dict[str, object]]:
    respostas: dict[int | str, dict[str, object]] = {}
    for item in (
        documentar(401, "nao-autenticado", "sessao-expirada"),
        documentar(403, "sem-permissao", "conta-suspensa", "origem-recusada"),
        documentar(404, "nao-encontrado"),
        documentar(
            503, "identidade-nao-configurada", "banco-nao-configurado", "armazenamento-nao-configurado", *indisponivel
        ),
        *itens,
    ):
        respostas.update(item)
    return respostas


def ndjson_comprimido(request: Request) -> bool:
    """Se o corpo de keypoints veio com gzip; recusa o que não é NDJSON."""
    tipo = request.headers.get("content-type", "").split(";")[0].strip().lower()
    codificacao = request.headers.get("content-encoding", "identity").strip().lower()
    if tipo != NDJSON or codificacao not in ("identity", "gzip"):
        raise ErroMidia("tipo-midia-invalido")
    return codificacao == "gzip"


class NovaSessao(BaseModel):
    tipo: Literal["luta", "treino"]
    inicio: datetime | None = None
    lado: Lado | None = Field(default=None, description="O lado do kendoca na luta; sem ele, não sei (#194)")

    @model_validator(mode="after")
    def _lado_so_em_luta(self) -> NovaSessao:
        if self.lado is not None and self.tipo != "luta":
            raise ValueError("só a sessão de luta tem lado")
        return self


class MudarLado(BaseModel):
    lado: Lado | None = Field(description="Aka ou Shiro; nulo quer dizer não sei")


class SessaoSaida(BaseModel):
    id: uuid.UUID
    tipo: Literal["luta", "treino"]
    inicio: datetime | None
    lado: Lado | None = Field(description="O lado do kendoca na luta, se ele disse (#194); sempre nulo no treino")
    criado_em: datetime


class VideoSaida(BaseModel):
    """Largura, altura e fps são os declarados pelo navegador; o servidor não os confere (R4)."""

    id: uuid.UUID
    sessao_id: uuid.UUID
    situacao: Literal["pendente", "disponivel", "descartado", "expirado"]
    tipo_midia: TipoMidia
    tamanho_bytes: int
    sha256: str
    largura: int
    altura: int
    fps: float
    # Consentimento de serviço e versão da declaração sobre terceiros (F06-07c1, #118); nulos antes da F06-07c1.
    consentimento_id: uuid.UUID | None
    versao_declaracao_terceiros: str | None
    deslocamento_ms: float = Field(description="Deslocamento do vídeo no relógio comum da sessão, em ms (F08-03)")
    gravado_em: datetime | None = Field(description="Data da gravação informada pelo navegador; não conferida")
    criado_em: datetime
    enviado_em: datetime | None
    descartado_em: datetime | None


class PoseSaida(BaseModel):
    id: uuid.UUID
    sessao_id: uuid.UUID
    video_id: uuid.UUID | None
    quadros: int
    sha256: str
    modelo_sha256: str
    criado_em: datetime


class AnaliseDaSessaoSaida(BaseModel):
    """Resumo de uma análise da sessão (F08-04b, #217), para ligar cada vídeo à sua análise; o documento fica na rota
    da análise."""

    id: uuid.UUID
    video_id: uuid.UUID | None
    pose_id: uuid.UUID | None
    esquema: Literal["match-analysis.v1", "training-analysis.v1", "fused-match-analysis.v1"]
    substitui_id: uuid.UUID | None = Field(description="A análise que esta corrige (correção de Aka e Shiro)")
    lados_invertidos: bool = Field(description="Aka e Shiro trocados em relação ao que o rastreamento decidiu")
    criada_em: datetime


class SessaoDetalhe(SessaoSaida):
    videos: list[VideoSaida]
    poses: list[PoseSaida]
    analises: list[AnaliseDaSessaoSaida] = Field(description="As análises da sessão, da mais antiga para a mais nova")


class NovoVideo(BaseModel):
    sha256: Sha256
    tamanho_bytes: int = Field(gt=0)
    tipo_midia: TipoMidia
    largura: int = Field(gt=0, le=16384)
    altura: int = Field(gt=0, le=16384)
    fps: Decimal = Field(gt=0, le=1000, max_digits=12, decimal_places=6)
    # Versão vigente da declaração `terceiros` (GET /api/v1/termos): as outras pessoas filmadas autorizaram o uso.
    declaracao_terceiros: str = Field(min_length=1, max_length=TERM_VERSION_MAX)
    # Sem o campo (ou nulo), o deslocamento é 0.
    deslocamento_ms: Deslocamento | None = None
    gravado_em: datetime | None = Field(
        default=None, description="Data e hora da gravação, se lidas do arquivo; o servidor não as confere"
    )


class MudarDeslocamento(BaseModel):
    deslocamento_ms: Deslocamento


class UrlSaida(BaseModel):
    """URL relativa ao servidor da API, válida até `expira_em`, sem cookie. Não a registre em logs."""

    url: str
    metodo: Literal["PUT", "GET"]
    expira_em: datetime


class VideoEnvio(BaseModel):
    video: VideoSaida
    envio: UrlSaida


def sessao_saida(sessao: SessaoAnalise) -> SessaoSaida:
    return SessaoSaida(
        id=sessao.id,
        tipo=sessao.tipo,  # type: ignore[arg-type]
        inicio=sessao.inicio,
        lado=sessao.lado,  # type: ignore[arg-type]
        criado_em=sessao.criado_em,
    )


def video_saida(video: Video) -> VideoSaida:
    assert video.sessao_id is not None
    return VideoSaida(
        id=video.id,
        sessao_id=video.sessao_id,
        situacao=video.situacao,  # type: ignore[arg-type]
        tipo_midia=video.tipo_midia,  # type: ignore[arg-type]
        tamanho_bytes=video.tamanho_bytes,
        sha256=video.sha256,
        largura=video.largura,
        altura=video.altura,
        fps=float(video.fps),
        consentimento_id=video.consentimento_id,
        versao_declaracao_terceiros=video.versao_declaracao_terceiros,
        deslocamento_ms=float(video.deslocamento_ms),
        gravado_em=video.gravado_em,
        criado_em=video.criado_em,
        enviado_em=video.enviado_em,
        descartado_em=video.descartado_em,
    )


def pose_saida(ref: PoseRef) -> PoseSaida:
    return PoseSaida(
        id=ref.id,
        sessao_id=ref.sessao_id,
        video_id=ref.video_id,
        quadros=ref.quadros,
        sha256=ref.sha256,
        modelo_sha256=ref.modelo_sha256,
        criado_em=ref.criado_em,
    )


def url_saida(url: UrlTemporaria) -> UrlSaida:
    return UrlSaida(url=url.url, metodo=url.metodo, expira_em=url.expira_em)  # type: ignore[arg-type]


@router.post(
    "/{dojo_id}/sessoes",
    status_code=201,
    summary="Cria uma sessão de luta ou de treino (só o kendoca)",
    responses=erros_midia(documentar(422, "entrada-invalida")),
)
def criar_sessao(dojo_id: uuid.UUID, dados: NovaSessao, servico: ServicoMidia) -> SessaoSaida:
    return sessao_saida(servico.criar_sessao(dojo_id, dados.tipo, dados.inicio, dados.lado))


@router.patch(
    "/{dojo_id}/sessoes/{sessao_id}",
    summary="Muda o lado do kendoca na própria luta (só o titular; #194)",
    responses=erros_midia(documentar(409, "sessao-nao-e-luta"), documentar(422, "entrada-invalida")),
)
def mudar_lado(dojo_id: uuid.UUID, sessao_id: uuid.UUID, dados: MudarLado, servico: ServicoMidia) -> SessaoSaida:
    return sessao_saida(servico.mudar_lado(dojo_id, sessao_id, dados.lado))


@router.get(
    "/{dojo_id}/sessoes/{sessao_id}",
    summary="A própria sessão, ou a de quem compartilhou, com os vídeos, os keypoints e as análises",
    responses=erros_midia(),
)
def ver_sessao(dojo_id: uuid.UUID, sessao_id: uuid.UUID, servico: ServicoMidia) -> SessaoDetalhe:
    detalhe = servico.ver_sessao(dojo_id, sessao_id)
    return SessaoDetalhe(
        **sessao_saida(detalhe.sessao).model_dump(),
        videos=[video_saida(v) for v in detalhe.videos],
        poses=[pose_saida(p) for p in detalhe.poses],
        analises=[
            AnaliseDaSessaoSaida(
                id=item.analise.id,
                video_id=item.analise.video_id,
                pose_id=item.analise.pose_id,
                esquema=item.analise.esquema,  # type: ignore[arg-type]
                substitui_id=item.analise.substitui_id,
                lados_invertidos=item.lados_invertidos,
                criada_em=item.analise.criada_em,
            )
            for item in detalhe.analises
        ],
    )


@router.post(
    "/{dojo_id}/sessoes/{sessao_id}/videos",
    status_code=201,
    summary=(
        "Declara um vídeo e devolve a URL de envio (PUT, 15 minutos); exige o consentimento de serviço vigente. "
        "Até 4 vídeos por sessão"
    ),
    responses=erros_midia(
        documentar(403, "sem-permissao", "consentimento-ausente", "conta-suspensa", "origem-recusada"),
        documentar(409, "termo-desatualizado", "limite-videos"),
        documentar(413, "objeto-grande"),
        documentar(422, "entrada-invalida"),
    ),
)
def criar_video(dojo_id: uuid.UUID, sessao_id: uuid.UUID, dados: NovoVideo, servico: ServicoMidia) -> VideoEnvio:
    envio = servico.criar_video(
        dojo_id,
        sessao_id,
        sha256=dados.sha256,
        tamanho=dados.tamanho_bytes,
        tipo_midia=dados.tipo_midia,
        largura=dados.largura,
        altura=dados.altura,
        fps=dados.fps,
        declaracao_terceiros=dados.declaracao_terceiros,
        deslocamento_ms=Decimal(0) if dados.deslocamento_ms is None else dados.deslocamento_ms,
        gravado_em=dados.gravado_em,
    )
    return VideoEnvio(video=video_saida(envio.video), envio=url_saida(envio.url))


CORPO_POSES: dict[str, Any] = {
    "requestBody": {
        "required": True,
        "description": "Um quadro pose.v1 por linha (NDJSON); com `Content-Encoding: gzip`, comprimido.",
        "content": {NDJSON: {"schema": {"type": "string", "format": "binary"}}},
    }
}


@router.post(
    "/{dojo_id}/sessoes/{sessao_id}/poses",
    status_code=201,
    summary="Envia os keypoints pose.v1 da sessão, validados quadro a quadro; exige o consentimento de serviço vigente",
    openapi_extra=CORPO_POSES,
    responses=erros_midia(
        documentar(403, "sem-permissao", "consentimento-ausente", "conta-suspensa", "origem-recusada"),
        documentar(409, "video-indisponivel"),
        documentar(413, "objeto-grande"),
        documentar(415, "tipo-midia-invalido"),
        documentar(422, "pose-invalida", "pose-modelo-nao-aprovado", "entrada-invalida"),
        indisponivel=("pose-nao-configurada",),
    ),
)
def enviar_poses(
    dojo_id: uuid.UUID,
    sessao_id: uuid.UUID,
    request: Request,
    servico: ServicoMidia,
    video_id: Annotated[uuid.UUID | None, Query(description="Vídeo da mesma sessão, se houver")] = None,
) -> PoseSaida:
    comprimido = ndjson_comprimido(request)
    ref = servico.enviar_poses(dojo_id, sessao_id, video_id, corpo_em_trechos(request), comprimido=comprimido)
    return pose_saida(ref)
