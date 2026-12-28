"""Laboratório de IA em `/api/v1/admin/laboratorio` (F09-02, #278; decisões LC1 a LC7; F09-03, #299: LE1 a LE10).

Só o administrador da plataforma. As rotas registram fontes, licenças e vídeos, sem receber nenhum arquivo: o vídeo
fica na pasta do responsável. Cada vídeo volta com `pode_treinar` e os motivos, calculados na hora.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Literal, Self

from fastapi import APIRouter, Depends, Path, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import ServicoExtracoes, ServicoLaboratorio, conferir_origem, corpo_em_trechos
from senpai_backend.api.erros import documentar
from senpai_backend.api.rotas.sessoes import CORPO_POSES, ndjson_comprimido
from senpai_backend.laboratorio import extracoes, regras
from senpai_backend.laboratorio.regras import Motivo
from senpai_backend.laboratorio.servico import NovaLicenca, NovoVideo, VideoSituacao
from senpai_backend.models.base import SHA256_PATTERN
from senpai_backend.models.laboratorio import (
    LICENSE_REF_MAX,
    SOURCE_ADDRESS_MAX,
    SOURCE_NAME_MAX,
    YOUTUBE_ID_PATTERN,
    LabExtracao,
)

router = APIRouter(prefix=f"{PREFIXO}/admin/laboratorio", tags=["laboratorio"], dependencies=[Depends(conferir_origem)])

LIMITE_PADRAO = 50
LIMITE_MAXIMO = 200
TAMANHO_MAXIMO = 2**63 - 1
TipoFonte = Literal["youtube", "propria"]
Finalidade = Literal["treino", "referencia"]
NaoServe = Literal["cortes", "camera-lenta", "camera-em-movimento", "fora-do-quadro", "outro"]
SituacaoExtracao = Literal["aberta", "concluida", "recusada", "cancelada", "apagada"]
Recusa = Literal["arquivo-ilegivel", "sem-quadros", "sem-pessoas"]
Execucao = Literal["webgpu", "cpu"]
# Hashes por busca: a tela manda uma pasta grande em várias buscas.
BUSCA_MAXIMA = 200
DURACAO_MAXIMA_MS = 24 * 60 * 60 * 1000
PEDACO_NUMERO_MAXIMO = 99_999_999  # os 8 dígitos da chave no armazenamento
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


class FonteCorrecao(BaseModel):
    nome: Nome
    endereco: Endereco | None = Field(description="Endereço do canal; nulo quer dizer sem endereço")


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


class BuscaVideos(BaseModel):
    sha256: list[Annotated[str, StringConstraints(pattern=SHA256_PATTERN)]] = Field(
        min_length=1, max_length=BUSCA_MAXIMA
    )


class NaoServeEntrada(BaseModel):
    motivo: NaoServe


class NovaExtracao(BaseModel):
    duracao_ms: float | None = Field(
        default=None,
        gt=0,
        le=DURACAO_MAXIMA_MS,
        allow_inf_nan=False,
        description="Duração do vídeo, se o arquivo a informa",
    )


class FimExtracao(BaseModel):
    pedacos: int = Field(ge=0, le=PEDACO_NUMERO_MAXIMO, description="Quantos pedaços foram enviados")


class LabExtracaoSaida(BaseModel):
    id: uuid.UUID
    video_id: uuid.UUID
    situacao: SituacaoExtracao
    recusa: Recusa | None = Field(description="Por que foi recusada; nulo nas outras situações")
    duracao_ms: float | None = Field(description="Duração do vídeo, dita pelo navegador")
    pedacos: int = Field(description="Quantos pedaços chegaram; é também o número do próximo")
    bytes: int = Field(description="Tamanho das poses comprimidas")
    quadros: int
    quadros_com_pessoa: int
    quadros_com_duas: int = Field(description="Quadros com duas pessoas ou mais")
    ultimo_quadro: int | None = Field(description="`frame_index` do último quadro recebido, para continuar dele")
    inicio_ms: float | None = Field(description="Instante do primeiro quadro no vídeo")
    fim_ms: float | None = Field(description="Instante do último quadro recebido, para continuar dele")
    fps: float | None = Field(description="Quadros extraídos por segundo de vídeo, medidos")
    maior_intervalo_ms: float | None = Field(description="Maior intervalo entre dois quadros seguidos")
    modelo_sha256: str | None
    execucao: Execucao | None = Field(description="Onde o motor rodou no navegador")
    iniciada_em: datetime
    atualizada_em: datetime
    encerrada_em: datetime | None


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
    pode_extrair: bool = Field(description="Se as poses podem ser extraídas agora; a referência também é extraída")
    nao_serve: NaoServe | None = Field(description="Motivo da marca de que o vídeo não serve, se houver")
    nao_serve_em: datetime | None
    extracao: LabExtracaoSaida | None = Field(description="A extração com poses, ou a última tentativa")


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


def _extracao(e: LabExtracao) -> LabExtracaoSaida:
    return LabExtracaoSaida(
        id=e.id,
        video_id=e.video_id,
        situacao=e.situacao,  # type: ignore[arg-type]
        recusa=e.recusa,  # type: ignore[arg-type]
        duracao_ms=e.duracao_ms,
        pedacos=len(e.pedacos_sha256),
        bytes=e.bytes,
        quadros=e.quadros,
        quadros_com_pessoa=e.quadros_com_pessoa,
        quadros_com_duas=e.quadros_com_duas,
        ultimo_quadro=extracoes.ultimo_quadro(e),
        inicio_ms=e.inicio_ms,
        fim_ms=e.fim_ms,
        fps=extracoes.fps(e),
        maior_intervalo_ms=e.maior_intervalo_ms,
        modelo_sha256=e.modelo_sha256,
        execucao=e.execucao,  # type: ignore[arg-type]
        iniciada_em=e.iniciada_em,
        atualizada_em=e.atualizada_em,
        encerrada_em=e.encerrada_em,
    )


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
        pode_extrair=regras.pode_extrair(situacao.motivos),
        nao_serve=v.nao_serve_motivo,  # type: ignore[arg-type]
        nao_serve_em=v.nao_serve_em,
        extracao=None if situacao.extracao is None else _extracao(situacao.extracao),
    )


@router.get("/fontes", summary="Fontes de vídeo do laboratório (administrador)", responses=_erros())
def fontes(servico: ServicoLaboratorio) -> list[FonteSaida]:
    return [FonteSaida.model_validate(f) for f in servico.fontes()]


@router.post("/fontes", status_code=201, summary="Registra uma fonte de vídeo (administrador)", responses=_erros())
def criar_fonte(dados: FonteEntrada, servico: ServicoLaboratorio) -> FonteSaida:
    return FonteSaida.model_validate(servico.criar_fonte(dados.tipo, dados.nome, dados.endereco))


@router.put(
    "/fontes/{fonte_id}",
    summary="Corrige o nome e o endereço de uma fonte; o tipo não muda (administrador)",
    responses=_erros(_AUSENTE),
)
def corrigir_fonte(fonte_id: uuid.UUID, dados: FonteCorrecao, servico: ServicoLaboratorio) -> FonteSaida:
    return FonteSaida.model_validate(servico.corrigir_fonte(fonte_id, dados.nome, dados.endereco))


@router.delete(
    "/fontes/{fonte_id}",
    status_code=204,
    summary="Apaga, sem volta, uma fonte que nunca teve vídeo, com as licenças dela (administrador)",
    responses=_erros(_AUSENTE, documentar(409, "fonte-com-videos")),
)
def apagar_fonte(fonte_id: uuid.UUID, servico: ServicoLaboratorio) -> None:
    servico.apagar_fonte(fonte_id)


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
    summary="Retira um vídeo do laboratório e apaga as poses dele, sem volta (administrador)",
    responses=_erros(
        _AUSENTE,
        documentar(409, "video-retirado"),
        documentar(503, "identidade-nao-configurada", "banco-nao-configurado", "armazenamento-nao-configurado"),
    ),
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


@router.post(
    "/videos/procurar",
    summary="Os vídeos já registrados com esses SHA-256, para reconhecer os arquivos de uma pasta (administrador)",
    responses=_erros(),
)
def procurar_videos(dados: BuscaVideos, servico: ServicoLaboratorio) -> list[LabVideoSaida]:
    return [_video(v) for v in servico.procurar_videos(dados.sha256)]


@router.put(
    "/videos/{video_id}/nao-serve",
    summary="Marca que o vídeo não serve, com o motivo (administrador)",
    responses=_erros(_AUSENTE, documentar(409, "video-retirado")),
)
def marcar_nao_serve(video_id: uuid.UUID, dados: NaoServeEntrada, servico: ServicoLaboratorio) -> LabVideoSaida:
    return _video(servico.marcar_nao_serve(video_id, dados.motivo))


@router.delete(
    "/videos/{video_id}/nao-serve",
    summary="Desfaz a marca de que o vídeo não serve (administrador)",
    responses=_erros(_AUSENTE, documentar(409, "video-retirado", "video-sem-marca")),
)
def desfazer_nao_serve(video_id: uuid.UUID, servico: ServicoLaboratorio) -> LabVideoSaida:
    return _video(servico.desfazer_nao_serve(video_id))


_SEM_ARMAZENAMENTO = ("identidade-nao-configurada", "banco-nao-configurado", "armazenamento-nao-configurado")


@router.post(
    "/videos/{video_id}/extracao",
    summary="Abre a extração das poses de um vídeo, ou devolve a que está aberta para continuar (administrador)",
    responses=_erros(
        _AUSENTE,
        documentar(409, "video-retirado", "extracao-bloqueada", "extracao-concluida"),
        documentar(503, *_SEM_ARMAZENAMENTO, "pose-nao-configurada"),
    ),
)
def iniciar_extracao(video_id: uuid.UUID, dados: NovaExtracao, servico: ServicoExtracoes) -> LabExtracaoSaida:
    return _extracao(servico.iniciar(video_id, dados.duracao_ms))


@router.put(
    "/extracoes/{extracao_id}/pedacos/{numero}",
    summary="Envia um pedaço das poses, validado quadro a quadro; o `source_id` é o ID do vídeo (administrador)",
    openapi_extra=CORPO_POSES,
    responses=_erros(
        _AUSENTE,
        documentar(409, "extracao-bloqueada", "extracao-encerrada", "pedaco-fora-de-ordem", "pedaco-divergente"),
        documentar(413, "objeto-grande"),
        documentar(415, "tipo-midia-invalido"),
        documentar(422, "pose-invalida", "pose-modelo-nao-aprovado", "entrada-invalida"),
        documentar(503, *_SEM_ARMAZENAMENTO, "pose-nao-configurada"),
    ),
)
def enviar_pedaco(
    extracao_id: uuid.UUID,
    numero: Annotated[int, Path(ge=0, le=PEDACO_NUMERO_MAXIMO, description="A partir de 0, na ordem do vídeo")],
    request: Request,
    servico: ServicoExtracoes,
) -> LabExtracaoSaida:
    comprimido = ndjson_comprimido(request)
    return _extracao(servico.receber_pedaco(extracao_id, numero, corpo_em_trechos(request), comprimido=comprimido))


@router.post(
    "/extracoes/{extracao_id}/concluir",
    summary="Conclui a extração; sem nenhum quadro ou sem nenhuma pessoa, ela é recusada (administrador)",
    responses=_erros(
        _AUSENTE,
        documentar(409, "extracao-bloqueada", "extracao-encerrada", "pedaco-fora-de-ordem"),
        documentar(503, *_SEM_ARMAZENAMENTO),
    ),
)
def concluir_extracao(extracao_id: uuid.UUID, dados: FimExtracao, servico: ServicoExtracoes) -> LabExtracaoSaida:
    return _extracao(servico.concluir(extracao_id, dados.pedacos))


@router.post(
    "/extracoes/{extracao_id}/arquivo-ilegivel",
    summary="Recusa a extração porque o navegador não conseguiu ler o arquivo (administrador)",
    responses=_erros(_AUSENTE, documentar(409, "extracao-encerrada"), documentar(503, *_SEM_ARMAZENAMENTO)),
)
def recusar_ilegivel(extracao_id: uuid.UUID, servico: ServicoExtracoes) -> LabExtracaoSaida:
    return _extracao(servico.recusar_ilegivel(extracao_id))


@router.post(
    "/extracoes/{extracao_id}/cancelar",
    summary="Cancela a extração e apaga os pedaços recebidos (administrador)",
    responses=_erros(_AUSENTE, documentar(409, "extracao-encerrada"), documentar(503, *_SEM_ARMAZENAMENTO)),
)
def cancelar_extracao(extracao_id: uuid.UUID, servico: ServicoExtracoes) -> LabExtracaoSaida:
    return _extracao(servico.cancelar(extracao_id))


@router.get(
    "/manifesto",
    summary="Manifesto dos vídeos, sem nome nem endereço do canal (administrador)",
    responses=_erros(),
)
def manifesto(servico: ServicoLaboratorio) -> ManifestoSaida:
    return ManifestoSaida.model_validate(servico.manifesto())
