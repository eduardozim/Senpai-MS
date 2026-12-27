"""Laboratório de IA em `/api/v1/admin/laboratorio` (F09-02, #278; decisões LC1 a LC7).

Só o administrador da plataforma. As rotas registram fontes, licenças e vídeos, sem receber nenhum arquivo: o vídeo
fica na pasta do responsável. Cada vídeo volta com `pode_treinar` e os motivos, calculados na hora.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Literal, Self

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import ServicoLaboratorio, conferir_origem
from senpai_backend.api.erros import documentar
from senpai_backend.laboratorio.regras import Motivo
from senpai_backend.laboratorio.servico import NovaLicenca, NovoVideo, VideoSituacao
from senpai_backend.models.base import SHA256_PATTERN
from senpai_backend.models.laboratorio import (
    LICENSE_REF_MAX,
    SOURCE_ADDRESS_MAX,
    SOURCE_NAME_MAX,
    YOUTUBE_ID_PATTERN,
)

router = APIRouter(prefix=f"{PREFIXO}/admin/laboratorio", tags=["laboratorio"], dependencies=[Depends(conferir_origem)])

LIMITE_PADRAO = 50
LIMITE_MAXIMO = 200
TAMANHO_MAXIMO = 2**63 - 1
TipoFonte = Literal["youtube", "propria"]
Finalidade = Literal["treino", "referencia"]
Nome = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=SOURCE_NAME_MAX)]
Endereco = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=SOURCE_ADDRESS_MAX)]
Referencia = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=LICENSE_REF_MAX)]


def _erros(*itens: dict[int | str, dict[str, object]]) -> dict[int | str, dict[str, object]]:
    respostas: dict[int | str, dict[str, object]] = {}
    for item in (
        documentar(401, "nao-autenticado", "sessao-expirada"),
        documentar(403, "sem-permissao", "conta-suspensa", "origem-recusada"),
        documentar(422, "entrada-invalida"),
        documentar(503, "identidade-nao-configurada", "banco-nao-configurado"),
        *itens,
    ):
        respostas.update(item)
    return respostas


_AUSENTE = documentar(404, "nao-encontrado")


class _Saida(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class FonteEntrada(BaseModel):
    tipo: TipoFonte
    nome: Nome
    endereco: Endereco | None = Field(default=None, description="Endereço do canal, se houver")


class FonteSaida(_Saida):
    id: uuid.UUID
    tipo: TipoFonte
    nome: str
    endereco: str | None
    criada_em: datetime


class LicencaEntrada(BaseModel):
    permite_treino: bool = Field(description="A licença permite treinar modelos de IA")
    permite_comercial: bool = Field(description="A licença permite uso comercial")
    vale_de: date
    vale_ate: date | None = Field(default=None, description="Último dia de validade; nulo quer dizer sem prazo")
    sem_menores: bool = Field(description="Declaração: não há menores nos vídeos")
    filmados_autorizaram: bool = Field(description="Declaração: todos os filmados autorizaram")
    referencia: Referencia = Field(description="Onde está o documento; nunca o contrato nem dados pessoais")

    @model_validator(mode="after")
    def _validade(self) -> Self:
        if self.vale_ate is not None and self.vale_ate < self.vale_de:
            raise ValueError("validade")
        return self


class LicencaSaida(_Saida):
    id: uuid.UUID
    fonte_id: uuid.UUID
    permite_treino: bool
    permite_comercial: bool
    vale_de: date
    vale_ate: date | None
    sem_menores: bool
    filmados_autorizaram: bool
    referencia: str
    criada_em: datetime
    retirada_em: datetime | None


class LicencaAplicada(BaseModel):
    videos: int = Field(description="Quantos vídeos passaram a usar esta licença")


class VideoEntrada(BaseModel):
    fonte_id: uuid.UUID
    licenca_id: uuid.UUID | None = None
    sha256: str = Field(pattern=SHA256_PATTERN)
    tamanho_bytes: int = Field(gt=0, le=TAMANHO_MAXIMO)
    youtube_id: str | None = Field(
        default=None, pattern=YOUTUBE_ID_PATTERN, description="Obrigatório nos vídeos de canal do YouTube"
    )
    finalidade: Finalidade


class LabVideoSaida(BaseModel):
    id: uuid.UUID
    fonte_id: uuid.UUID
    licenca_id: uuid.UUID | None
    sha256: str
    tamanho_bytes: int
    youtube_id: str | None
    finalidade: Finalidade
    criado_em: datetime
    liberado_em: datetime | None
    retirado_em: datetime | None
    pode_treinar: bool
    motivos: list[Motivo] = Field(description="Por que não pode treinar; vazio quando pode")


class ItemManifestoSaida(_Saida):
    codigo: uuid.UUID
    sha256: str
    origem: TipoFonte
    licenca: uuid.UUID | None
    finalidade: Finalidade
    pode_treinar: bool
    motivos: list[Motivo]
    descarte: str


class ManifestoSaida(_Saida):
    versao: str
    gerado_em: datetime
    videos: list[ItemManifestoSaida]


def _video(situacao: VideoSituacao) -> LabVideoSaida:
    v = situacao.video
    return LabVideoSaida(
        id=v.id,
        fonte_id=v.fonte_id,
        licenca_id=v.licenca_id,
        sha256=v.sha256,
        tamanho_bytes=v.tamanho_bytes,
        youtube_id=v.youtube_id,
        finalidade=v.finalidade,  # type: ignore[arg-type]
        criado_em=v.criado_em,
        liberado_em=v.liberado_em,
        retirado_em=v.retirado_em,
        pode_treinar=not situacao.motivos,
        motivos=situacao.motivos,
    )


@router.get("/fontes", summary="Fontes de vídeo do laboratório (administrador)", responses=_erros())
def fontes(servico: ServicoLaboratorio) -> list[FonteSaida]:
    return [FonteSaida.model_validate(f) for f in servico.fontes()]


@router.post("/fontes", status_code=201, summary="Registra uma fonte de vídeo (administrador)", responses=_erros())
def criar_fonte(dados: FonteEntrada, servico: ServicoLaboratorio) -> FonteSaida:
    return FonteSaida.model_validate(servico.criar_fonte(dados.tipo, dados.nome, dados.endereco))


@router.get("/fontes/{fonte_id}/licencas", summary="Licenças de uma fonte (administrador)", responses=_erros(_AUSENTE))
def licencas(fonte_id: uuid.UUID, servico: ServicoLaboratorio) -> list[LicencaSaida]:
    return [LicencaSaida.model_validate(item) for item in servico.licencas(fonte_id)]


@router.post(
    "/fontes/{fonte_id}/licencas",
    status_code=201,
    summary="Registra uma licença da fonte, sem aplicá-la aos vídeos (administrador)",
    responses=_erros(_AUSENTE),
)
def criar_licenca(fonte_id: uuid.UUID, dados: LicencaEntrada, servico: ServicoLaboratorio) -> LicencaSaida:
    return LicencaSaida.model_validate(servico.criar_licenca(fonte_id, NovaLicenca(**dados.model_dump())))


@router.post(
    "/licencas/{licenca_id}/aplicar",
    summary="Aplica a licença a todos os vídeos da fonte que não foram retirados (administrador)",
    responses=_erros(_AUSENTE, documentar(409, "licenca-retirada")),
)
def aplicar_licenca(licenca_id: uuid.UUID, servico: ServicoLaboratorio) -> LicencaAplicada:
    return LicencaAplicada(videos=servico.aplicar_licenca(licenca_id))


@router.post(
    "/licencas/{licenca_id}/retirar",
    summary="Retira a licença, sem volta, e bloqueia os vídeos dela (administrador)",
    responses=_erros(_AUSENTE, documentar(409, "licenca-retirada")),
)
def retirar_licenca(licenca_id: uuid.UUID, servico: ServicoLaboratorio) -> LicencaSaida:
    return LicencaSaida.model_validate(servico.retirar_licenca(licenca_id))


@router.get("/videos", summary="Vídeos do laboratório, com a situação de cada um (administrador)", responses=_erros())
def videos(
    servico: ServicoLaboratorio,
    fonte_id: Annotated[uuid.UUID | None, Query()] = None,
    limite: Annotated[int, Query(ge=1, le=LIMITE_MAXIMO)] = LIMITE_PADRAO,
    antes: Annotated[
        datetime | None, Query(description="Pagina: o `criado_em` do último item da página anterior")
    ] = None,
    antes_id: Annotated[uuid.UUID | None, Query(description="Pagina: o `id` do último item da página anterior")] = None,
) -> list[LabVideoSaida]:
    return [_video(v) for v in servico.videos(fonte_id, antes, antes_id, limite)]


@router.post(
    "/videos",
    status_code=201,
    summary="Registra um vídeo pelo hash, sem enviar o arquivo (administrador)",
    responses=_erros(
        _AUSENTE,
        documentar(409, "licenca-retirada", "licenca-outra-fonte", "video-repetido"),
        documentar(422, "entrada-invalida", "id-youtube-incompativel"),
    ),
)
def registrar_video(dados: VideoEntrada, servico: ServicoLaboratorio) -> LabVideoSaida:
    return _video(servico.registrar_video(NovoVideo(**dados.model_dump())))


@router.post(
    "/videos/{video_id}/retirar",
    summary="Retira um vídeo do laboratório, sem volta (administrador)",
    responses=_erros(_AUSENTE, documentar(409, "video-retirado")),
)
def retirar_video(video_id: uuid.UUID, servico: ServicoLaboratorio) -> LabVideoSaida:
    return _video(servico.retirar_video(video_id))


@router.post(
    "/videos/{video_id}/liberar",
    summary="Confirma que um vídeo bloqueado do legado agora tem licença (administrador)",
    responses=_erros(_AUSENTE, documentar(409, "video-retirado", "video-sem-bloqueio")),
)
def liberar_video(video_id: uuid.UUID, servico: ServicoLaboratorio) -> LabVideoSaida:
    return _video(servico.liberar_video(video_id))


@router.get(
    "/manifesto",
    summary="Manifesto dos vídeos, sem nome nem endereço do canal (administrador)",
    responses=_erros(),
)
def manifesto(servico: ServicoLaboratorio) -> ManifestoSaida:
    return ManifestoSaida.model_validate(servico.manifesto())
