"""Limpeza dos envios abandonados (F06-05, #112; decisão R9). Roda pela linha de comando, com o usuário dono.

- Vídeo `pendente` criado há mais de `horas_pendentes` (padrão: 24 h) passa a `expirado`, com auditoria, e o
  temporário dele é apagado.
- Temporário com mais de `horas_temporarios` (padrão: 1 h) é apagado se não for de um vídeo ainda pendente: um
  arquivo parcial de um envio interrompido, ou o de um vídeo já concluído, expirado ou descartado.

Não há retenção automática dos vídeos disponíveis: ela depende da política por plano (PR-06 e F10).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from senpai_backend import auditoria
from senpai_backend.armazenamento.local import ArmazenamentoLocal, chave_temporaria
from senpai_backend.models.dominio import Video


@dataclass(frozen=True)
class Resultado:
    videos_expirados: int
    temporarios_apagados: int


def limpar(
    engine: Engine,
    armazenamento: ArmazenamentoLocal,
    agora: datetime,
    *,
    horas_temporarios: int = 1,
    horas_pendentes: int = 24,
) -> Resultado:
    with Session(engine) as db, db.begin():
        vencidos = db.scalars(
            select(Video)
            .where(Video.situacao == "pendente", Video.criado_em < agora - timedelta(hours=horas_pendentes))
            .with_for_update()
        ).all()
        for video in vencidos:
            video.situacao = "expirado"
            auditoria.registrar(
                db, "video.expirado", ator_id=None, alvo_tipo="video", alvo_id=video.id, dojo_id=video.dojo_id
            )
        expirados = [video.id for video in vencidos]
        pendentes = {chave_temporaria(i) for i in db.scalars(select(Video.id).where(Video.situacao == "pendente"))}
    for video_id in expirados:
        armazenamento.remover(chave_temporaria(video_id))
    apagar = [
        chave
        for chave in armazenamento.temporarios(agora - timedelta(hours=horas_temporarios))
        if chave not in pendentes
    ]
    for chave in apagar:
        armazenamento.remover(chave)
    return Resultado(len(expirados), len(apagar))
