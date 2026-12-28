"""Limpeza dos envios abandonados (F06-05, #112; decisão R9). Roda pela linha de comando, com o usuário dono.

- Vídeo `pendente` criado há mais de `horas_pendentes` (padrão: 24 h) passa a `expirado`, com auditoria, e o
  temporário dele é apagado.
- Temporário com mais de `horas_temporarios` (padrão: 1 h) é apagado se não for de um vídeo ainda pendente: um
  arquivo parcial de um envio interrompido, ou o de um vídeo já concluído, expirado ou descartado.

- Exportação dos dados com o prazo vencido (F06-07c2, #118; T8): o arquivo é apagado e a linha fica com
  `apagada_em`, com auditoria.

- IA da preparação física (A3 + A4, Senpai_Mobile_Android#3; ADR 0013), com o mesmo `horas_pendentes`: foto
  `pendente` passa a `expirada`; foto `enviada` que nenhuma leitura usou é apagada; tarefa de IA encerrada há mais
  de 24 h perde o resultado e o pedido (`resultado` nulo, `parametros` vazio), que têm dado de saúde.

- Transmissão ao vivo aberta sem mensagem há mais de 10 minutos (F08-06a, #223; L8) passa a `abandonada`, e os
  pedaços dela são apagados.

- Extração do laboratório de IA encerrada sem poses (F09-03, #299): os pedaços que sobraram de uma falha são apagados.

Não há retenção automática dos vídeos disponíveis: ela depende da política por plano (PR-06 e F10).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import Engine, Text, null, select, update
from sqlalchemy.orm import Session

from senpai_backend import auditoria
from senpai_backend.armazenamento.local import ArmazenamentoLocal, chave_temporaria
from senpai_backend.models.dominio import (
    IA_TASK_KINDS,
    TASK_FINAL_STATES,
    TRANSMISSION_IDLE_MINUTES,
    PreparacaoFoto,
    Tarefa,
    Transmissao,
    Video,
)
from senpai_backend.models.identidade import Exportacao
from senpai_backend.models.laboratorio import EXTRACTION_ACTIVE, LabExtracao


@dataclass(frozen=True)
class Resultado:
    videos_expirados: int
    temporarios_apagados: int
    exportacoes_apagadas: int = 0
    fotos_apagadas: int = 0
    tarefas_ia_limpas: int = 0
    transmissoes_abandonadas: int = 0
    extracoes_limpas: int = 0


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
        limite = agora - timedelta(hours=horas_pendentes)
        fotos = db.scalars(
            select(PreparacaoFoto)
            .where(PreparacaoFoto.situacao.in_(("pendente", "enviada")), PreparacaoFoto.criada_em < limite)
            .with_for_update()
        ).all()
        arquivos_fotos = []
        for foto in fotos:
            arquivos_fotos.append(chave_temporaria(foto.id) if foto.storage_ref is None else foto.storage_ref)
            foto.situacao = "expirada" if foto.situacao == "pendente" else "apagada"
            foto.storage_ref = None
            foto.apagada_em = agora
            auditoria.registrar(db, f"preparacao.foto_{foto.situacao}", ator_id=None, alvo_tipo="foto", alvo_id=foto.id)
        pendentes |= {
            chave_temporaria(i)
            for i in db.scalars(select(PreparacaoFoto.id).where(PreparacaoFoto.situacao == "pendente"))
        }
        limpas = db.execute(
            update(Tarefa)
            .where(
                Tarefa.tipo.in_(IA_TASK_KINDS),
                Tarefa.situacao.in_(TASK_FINAL_STATES),
                Tarefa.concluida_em < agora - timedelta(hours=24),
                Tarefa.resultado.is_not(None) | (Tarefa.parametros.cast(Text) != "{}"),
            )
            .values(resultado=null(), parametros={})  # SQL NULL, não o `null` do JSON
            .returning(Tarefa.id)
        ).all()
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
        paradas = db.scalars(
            select(Transmissao)
            .where(
                Transmissao.situacao == "aberta",
                Transmissao.atualizada_em < agora - timedelta(minutes=TRANSMISSION_IDLE_MINUTES),
            )
            .with_for_update()
        ).all()
        pedacos = []
        for transmissao in paradas:
            pedacos.append((transmissao.dojo_id, transmissao.id, transmissao.lotes))
            transmissao.situacao = "abandonada"
            transmissao.encerrada_em = agora
        encerradas = db.scalars(select(LabExtracao.id).where(LabExtracao.situacao.not_in(EXTRACTION_ACTIVE))).all()
    # Depois do commit: no pior caso sobra um arquivo sem registro, nunca um registro apontando para o nada.
    for chave in exportacoes:
        armazenamento.remover(chave)
    for video_id in expirados:
        armazenamento.remover(chave_temporaria(video_id))
    for chave in arquivos_fotos:
        armazenamento.remover(chave)
    for dojo_id, transmissao_id, lotes in pedacos:
        armazenamento.remover_pedacos(dojo_id, transmissao_id, lotes)
    extracoes = sum(armazenamento.remover_extracao(extracao_id) for extracao_id in encerradas)
    apagar = [
        chave
        for chave in armazenamento.temporarios(agora - timedelta(hours=horas_temporarios))
        if chave not in pendentes
    ]
    for chave in apagar:
        armazenamento.remover(chave)
    return Resultado(
        videos_expirados=len(expirados),
        temporarios_apagados=len(apagar),
        exportacoes_apagadas=len(exportacoes),
        fotos_apagadas=len(arquivos_fotos),
        tarefas_ia_limpas=len(limpas),
        transmissoes_abandonadas=len(pedacos),
        extracoes_limpas=extracoes,
    )
