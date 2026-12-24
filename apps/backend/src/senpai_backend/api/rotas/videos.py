"""Vídeos da própria sessão em `/api/v1/dojos/{id}/videos` (F06-05, #112; R3, R5 e R9).

Só o kendoca dono do vídeo conclui o envio e descarta. A URL de leitura também sai para quem recebeu o
compartilhamento com o escopo `videos` (F06-07a, #116). As negações seguem as das sessões.

O titular ajusta o deslocamento de sincronia do vídeo (`PATCH /videos/{video_id}`, F08-03, #211; II4); quem tem o
compartilhamento, não.

A URL de leitura dos keypoints (`/poses/{pose_id}/url`, F07-06a, #150; EE2) fica aqui porque segue a mesma regra do
vídeo: o titular e, compartilhado, só com o escopo `videos`.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends

from senpai_backend.api.config import PREFIXO
from senpai_backend.api.dependencias import ServicoMidia, conferir_origem
from senpai_backend.api.erros import documentar
from senpai_backend.api.rotas.sessoes import (
    MudarDeslocamento,
    UrlSaida,
    VideoSaida,
    erros_midia,
    url_saida,
    video_saida,
)

router = APIRouter(prefix=f"{PREFIXO}/dojos", tags=["videos"], dependencies=[Depends(conferir_origem)])


@router.patch(
    "/{dojo_id}/videos/{video_id}",
    summary="Ajusta o deslocamento de sincronia do vídeo na sessão (só o titular; F08-03)",
    responses=erros_midia(documentar(409, "video-indisponivel"), documentar(422, "entrada-invalida")),
)
def mudar_deslocamento(
    dojo_id: uuid.UUID, video_id: uuid.UUID, dados: MudarDeslocamento, servico: ServicoMidia
) -> VideoSaida:
    return video_saida(servico.mudar_deslocamento(dojo_id, video_id, dados.deslocamento_ms))


@router.post(
    "/{dojo_id}/videos/{video_id}/concluir",
    summary="Confere o arquivo enviado (tamanho e SHA-256) e deixa o vídeo disponível",
    responses=erros_midia(
        documentar(409, "video-nao-enviado", "video-indisponivel"), documentar(422, "objeto-divergente")
    ),
)
def concluir(dojo_id: uuid.UUID, video_id: uuid.UUID, servico: ServicoMidia) -> VideoSaida:
    return video_saida(servico.concluir_video(dojo_id, video_id))


@router.get(
    "/{dojo_id}/videos/{video_id}/url",
    summary="URL temporária de leitura do vídeo (GET, 5 minutos, aceita Range); compartilhado, só com o escopo videos",
    responses=erros_midia(documentar(409, "video-indisponivel")),
)
def url(dojo_id: uuid.UUID, video_id: uuid.UUID, servico: ServicoMidia) -> UrlSaida:
    return url_saida(servico.url_video(dojo_id, video_id))


@router.get(
    "/{dojo_id}/poses/{pose_id}/url",
    summary="URL temporária dos keypoints (GET, 5 minutos, NDJSON com gzip); compartilhado, só com o escopo videos",
    responses=erros_midia(),
)
def url_pose(dojo_id: uuid.UUID, pose_id: uuid.UUID, servico: ServicoMidia) -> UrlSaida:
    return url_saida(servico.url_pose(dojo_id, pose_id))


@router.delete(
    "/{dojo_id}/videos/{video_id}",
    status_code=204,
    summary="Descarta o vídeo: apaga o arquivo e mantém o registro, com o hash e a data",
    responses=erros_midia(documentar(409, "video-indisponivel")),
)
def descartar(dojo_id: uuid.UUID, video_id: uuid.UUID, servico: ServicoMidia) -> None:
    servico.descartar_video(dojo_id, video_id)
