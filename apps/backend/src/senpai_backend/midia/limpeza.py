"""Limpeza dos envios abandonados (F06-05, #112; decisão R9). Roda pela linha de comando, com o usuário dono.

- Vídeo `pendente` criado há mais de `horas_pendentes` (padrão: 24 h) passa a `expirado`, com auditoria, e o
  temporário dele é apagado.
- Temporário com mais de `horas_temporarios` (padrão: 1 h) é apagado se não for de um vídeo ainda pendente: um
  arquivo parcial de um envio interrompido, ou o de um vídeo já concluído, expirado ou descartado.

- Exportação dos dados com o prazo vencido (F06-07c2, #118; T8): o arquivo é apagado e a linha fica com
  `apagada_em`, com auditoria.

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
from senpai_backend.models.identidade import Exportacao


@dataclass(frozen=True)
class Resultado:
    videos_expirados: int
    temporarios_apagados: int
    exportacoes_apagadas: int = 0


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
        vencidas = db.scalars(
            select(Exportacao)
            .where(Exportacao.storage_ref.is_not(None), Exportacao.expira_em <= agora)
            .with_for_update()
        ).all()
        exportacoes = []
        for exportacao in vencidas:
            assert exportacao.storage_ref is not None
            exportacoes.append(exportacao.storage_ref)
            exportacao.storage_ref = None
            exportacao.apagada_em = agora
            auditoria.registrar(db, "exportacao.apagada", ator_id=None, alvo_tipo="exportacao", alvo_id=exportacao.id)
    # Depois do commit: no pior caso sobra um arquivo sem registro, nunca um registro apontando para o nada.
    for chave in exportacoes:
        armazenamento.remover(chave)
    for video_id in expirados:
        armazenamento.remover(chave_temporaria(video_id))
    apagar = [
        chave
        for chave in armazenamento.temporarios(agora - timedelta(hours=horas_temporarios))
        if chave not in pendentes
    ]
    for chave in apagar:
        armazenamento.remover(chave)
    return Resultado(len(expirados), len(apagar), len(exportacoes))
