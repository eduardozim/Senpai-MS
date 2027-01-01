"""Laboratório de IA, schema `app` (F09-02, #278; decisões LC1 a LC7; F09-03, #299: LE4 a LE10).

- **Fora dos dojos** (LC1): nenhuma das tabelas tem `dojo_id`. O RLS só mostra as linhas ao administrador da
  plataforma (LC2).
- **`lab_licenca` não se edita:** o `senpai_app` só pode gravar a retirada. Corrigir ou renovar é registrar outra.
- **`lab_video`:** só o registro; o arquivo fica na pasta do responsável (LB3). A licença tem de ser da mesma fonte,
  o que a chave estrangeira composta garante.
- **`lab_extracao`:** uma linha por tentativa de extrair as poses de um vídeo. As poses ficam cifradas no armazenamento,
  em pedaços; aqui ficam o SHA-256 de cada um e as medidas. Retirar o vídeo apaga os arquivos, e a linha fica.
- **`lab_acompanhamento`, `lab_trilha` e `lab_sugestao`** (entrega 3, #310): os dois lutadores que a pessoa marcou, onde
  eles estão em cada quadro (só o número da pessoa, sem pontos do corpo) e os golpes que as regras sugerem. Refazer as
  sugestões marca as antigas como substituídas; nenhuma é apagada.
- **`lab_resposta` e `lab_assistido`** (3b-1, #322): o que a pessoa respondeu sobre cada golpe e quem assistiu ao vídeo
  inteiro. Nenhuma linha muda: corrigir uma resposta cria outra.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Double,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from senpai_backend.models.base import SCHEMA_APP, Base, created_at, one_of, sha256_check, uuid_pk

SOURCE_KINDS = ("youtube", "propria")
VIDEO_PURPOSES = ("treino", "referencia")
SOURCE_NAME_MAX = 200
SOURCE_ADDRESS_MAX = 300
LICENSE_REF_MAX = 200
YOUTUBE_ID_PATTERN = "^[A-Za-z0-9_-]{11}$"
# Por que a pessoa marcou que o vídeo não serve (LE8).
UNSUITABLE_REASONS = ("cortes", "camera-lenta", "camera-em-movimento", "fora-do-quadro", "outro")
EXTRACTION_STATES = ("aberta", "concluida", "recusada", "cancelada", "apagada")
# As que têm poses guardadas; no máximo uma por vídeo.
EXTRACTION_ACTIVE = ("aberta", "concluida")
# Recusa automática, só por fato (LE7).
EXTRACTION_REFUSALS = ("arquivo-ilegivel", "sem-quadros", "sem-pessoas")
# Golpes sugeridos na trilha dos lutadores marcados (entrega 3, #310).
SUGGESTION_TECHNIQUES = ("MEN", "KOTE", "DO", "TSUKI")
# Por que a sugestão merece dúvida (LO4).
SUGGESTION_REASONS = ("golpes-simultaneos", "troca-possivel", "lutador-perdido", "tecnica-indefinida")
# O que a pessoa responde sobre um golpe (LO6); só os dois primeiros dizem que houve golpe.
ANSWERS = ("ippon", "invalido", "nao-golpe", "descartar")
# Onde o motor rodou, sempre no navegador (ADR 0006).
EXTRACTION_RUNTIMES = ("webgpu", "cpu")

_APP = {"schema": SCHEMA_APP}


def _usuario() -> ForeignKey:
    return ForeignKey(f"{SCHEMA_APP}.usuario.id")


class LabFonte(Base):
    __tablename__ = "lab_fonte"
    __table_args__ = (
        one_of("tipo", SOURCE_KINDS, "tipo"),
        CheckConstraint(f"length(nome) BETWEEN 1 AND {SOURCE_NAME_MAX}", name="nome"),
        CheckConstraint(f"length(endereco) BETWEEN 1 AND {SOURCE_ADDRESS_MAX}", name="endereco"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tipo: Mapped[str] = mapped_column(Text, nullable=False)
    nome: Mapped[str] = mapped_column(Text, nullable=False)
    endereco: Mapped[str | None] = mapped_column(Text)
    criada_por: Mapped[uuid.UUID] = mapped_column(Uuid, _usuario(), nullable=False)
    criada_em: Mapped[datetime] = created_at()


class LabLicenca(Base):
    __tablename__ = "lab_licenca"
    __table_args__ = (
        # Alvo da chave composta de `lab_video`.
        UniqueConstraint("id", "fonte_id"),
        CheckConstraint("vale_ate IS NULL OR vale_ate >= vale_de", name="validade"),
        CheckConstraint(f"length(referencia) BETWEEN 1 AND {LICENSE_REF_MAX}", name="referencia"),
        CheckConstraint("(retirada_em IS NULL) = (retirada_por IS NULL)", name="retirada"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    fonte_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.lab_fonte.id"), nullable=False, index=True
    )
    permite_treino: Mapped[bool] = mapped_column(Boolean, nullable=False)
    permite_comercial: Mapped[bool] = mapped_column(Boolean, nullable=False)
    vale_de: Mapped[date] = mapped_column(Date, nullable=False)
    # Nulo: sem prazo final.
    vale_ate: Mapped[date | None] = mapped_column(Date)
    # Declarações do responsável; o sistema não confere os documentos.
    sem_menores: Mapped[bool] = mapped_column(Boolean, nullable=False)
    filmados_autorizaram: Mapped[bool] = mapped_column(Boolean, nullable=False)
    # Onde está o documento, como "pasta Licenças, item 3". Nunca o contrato.
    referencia: Mapped[str] = mapped_column(Text, nullable=False)
    criada_por: Mapped[uuid.UUID] = mapped_column(Uuid, _usuario(), nullable=False)
    criada_em: Mapped[datetime] = created_at()
    retirada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retirada_por: Mapped[uuid.UUID | None] = mapped_column(Uuid, _usuario())


class LabVideo(Base):
    __tablename__ = "lab_video"
    __table_args__ = (
        ForeignKeyConstraint(
            ["licenca_id", "fonte_id"], [f"{SCHEMA_APP}.lab_licenca.id", f"{SCHEMA_APP}.lab_licenca.fonte_id"]
        ),
        UniqueConstraint("sha256"),
        UniqueConstraint("youtube_id"),
        sha256_check(),
        CheckConstraint("tamanho_bytes > 0", name="tamanho"),
        CheckConstraint(f"youtube_id ~ '{YOUTUBE_ID_PATTERN}'", name="youtube_id"),
        one_of("finalidade", VIDEO_PURPOSES, "finalidade"),
        CheckConstraint("(retirado_em IS NULL) = (retirado_por IS NULL)", name="retirada"),
        CheckConstraint("(liberado_em IS NULL) = (liberado_por IS NULL)", name="liberacao"),
        one_of("nao_serve_motivo", UNSUITABLE_REASONS, "nao_serve_motivo"),
        CheckConstraint(
            "(nao_serve_em IS NULL) = (nao_serve_por IS NULL) AND (nao_serve_em IS NULL) = (nao_serve_motivo IS NULL)",
            name="nao_serve",
        ),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    fonte_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.lab_fonte.id"), nullable=False, index=True
    )
    licenca_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, index=True)
    sha256: Mapped[str] = mapped_column(Text, nullable=False)
    tamanho_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # Obrigatório nos vídeos de canal (conferido pelo serviço) e nulo nas gravações próprias.
    youtube_id: Mapped[str | None] = mapped_column(Text)
    finalidade: Mapped[str] = mapped_column(Text, nullable=False)
    criado_por: Mapped[uuid.UUID] = mapped_column(Uuid, _usuario(), nullable=False)
    criado_em: Mapped[datetime] = created_at()
    # Liberação de um vídeo bloqueado do legado (LC6).
    liberado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    liberado_por: Mapped[uuid.UUID | None] = mapped_column(Uuid, _usuario())
    retirado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retirado_por: Mapped[uuid.UUID | None] = mapped_column(Uuid, _usuario())
    # Marca de que o vídeo não serve (LE8); desfazer volta as três a nulo.
    nao_serve_motivo: Mapped[str | None] = mapped_column(Text)
    nao_serve_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    nao_serve_por: Mapped[uuid.UUID | None] = mapped_column(Uuid, _usuario())


class LabExtracao(Base):
    __tablename__ = "lab_extracao"
    __table_args__ = (
        one_of("situacao", EXTRACTION_STATES, "situacao"),
        one_of("recusa", EXTRACTION_REFUSALS, "recusa"),
        CheckConstraint("(situacao = 'recusada') = (recusa IS NOT NULL)", name="recusa_com_motivo"),
        CheckConstraint("(situacao = 'aberta') = (encerrada_em IS NULL)", name="encerramento"),
        CheckConstraint("situacao <> 'concluida' OR quadros_com_pessoa > 0", name="conclusao"),
        CheckConstraint("duracao_ms > 0", name="duracao"),
        CheckConstraint("jsonb_typeof(pedacos_sha256) = 'array'", name="pedacos"),
        CheckConstraint(
            "bytes >= 0 AND quadros_com_duas >= 0 AND quadros_com_duas <= quadros_com_pessoa "
            "AND quadros_com_pessoa <= quadros",
            name="contadores",
        ),
        sha256_check("modelo_sha256"),
        one_of("execucao", EXTRACTION_RUNTIMES, "execucao"),
        CheckConstraint(
            "(quadros = 0) = (modelo_sha256 IS NULL) AND (quadros = 0) = (execucao IS NULL)", name="modelo"
        ),
        Index(
            "uq_lab_extracao_ativa",
            "video_id",
            unique=True,
            postgresql_where=text("situacao IN ('aberta', 'concluida')"),
        ),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    video_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.lab_video.id"), nullable=False, index=True
    )
    situacao: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'aberta'"))
    recusa: Mapped[str | None] = mapped_column(Text)
    # Duração do vídeo, dita pelo navegador; nula quando o arquivo não a informa.
    duracao_ms: Mapped[float | None] = mapped_column(Double)
    # SHA-256 do NDJSON de cada pedaço, na ordem: diz quantos chegaram e reconhece o que vem repetido.
    pedacos_sha256: Mapped[list[str]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    # Tamanho das poses comprimidas, antes da cifra.
    bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    # O que o validador lembra entre os pedaços: modelo, tamanho da imagem e posição do último quadro. Sem keypoints.
    estado: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    modelo_sha256: Mapped[str | None] = mapped_column(Text)
    execucao: Mapped[str | None] = mapped_column(Text)
    quadros: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    quadros_com_pessoa: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    quadros_com_duas: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    inicio_ms: Mapped[float | None] = mapped_column(Double)
    fim_ms: Mapped[float | None] = mapped_column(Double)
    maior_intervalo_ms: Mapped[float | None] = mapped_column(Double)
    iniciada_por: Mapped[uuid.UUID] = mapped_column(Uuid, _usuario(), nullable=False)
    iniciada_em: Mapped[datetime] = created_at()
    atualizada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    encerrada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LabAcompanhamento(Base):
    """Um por extração. Cada marca da pessoa abre um trecho, que vai até a marca seguinte ou o fim do vídeo."""

    __tablename__ = "lab_acompanhamento"
    __table_args__ = (CheckConstraint("jsonb_typeof(trechos) = 'array'", name="trechos"), _APP)

    extracao_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.lab_extracao.id"), primary_key=True
    )
    # Em ordem: onde foi marcado, quem marcou, até onde foi seguido e quem se perdeu (`lutadores.Trecho`).
    trechos: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    # Quando os golpes foram sugeridos; nulo se a trilha mudou depois.
    sugestoes_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class LabTrilha(Base):
    """Quem é cada lutador nos quadros de um pedaço: `[pessoa 1, pessoa 2, dúvida]` por quadro (dúvida: 1, 2 ou 3).

    Quadro sem item, no fim ou num pedaço sem linha, é quadro sem nenhum dos dois.
    """

    __tablename__ = "lab_trilha"
    __table_args__ = (CheckConstraint("jsonb_typeof(quadros) = 'array'", name="quadros"), _APP)

    extracao_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.lab_extracao.id"), primary_key=True
    )
    pedaco: Mapped[int] = mapped_column(Integer, primary_key=True)
    quadros: Mapped[list[list[int | None]]] = mapped_column(JSONB, nullable=False)


class LabSugestao(Base):
    """Um golpe que as regras acharam na trilha de um lutador. A técnica é só uma sugestão (LO7)."""

    __tablename__ = "lab_sugestao"
    __table_args__ = (
        CheckConstraint("lutador IN (1, 2)", name="lutador"),
        one_of("tecnica", SUGGESTION_TECHNIQUES, "tecnica"),
        CheckConstraint("inicio_ms <= impacto_ms AND impacto_ms <= fim_ms", name="instantes"),
        CheckConstraint("jsonb_typeof(motivos) = 'array'", name="motivos"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    extracao_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.lab_extracao.id"), nullable=False, index=True
    )
    lutador: Mapped[int] = mapped_column(Integer, nullable=False)
    inicio_ms: Mapped[float] = mapped_column(Double, nullable=False)
    impacto_ms: Mapped[float] = mapped_column(Double, nullable=False)
    fim_ms: Mapped[float] = mapped_column(Double, nullable=False)
    tecnica: Mapped[str | None] = mapped_column(Text)
    motivos: Mapped[list[str]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    # O que o filtro do laboratório achou (LX3, #334); nulo enquanto não foi avaliada.
    provavel: Mapped[bool | None] = mapped_column(Boolean)
    # Versão das regras de Kendo que sugeriram.
    regras: Mapped[str] = mapped_column(Text, nullable=False)
    criada_em: Mapped[datetime] = created_at()
    substituida_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LabResposta(Base):
    """O que a pessoa respondeu sobre um golpe (LO6 e LO9): de um vídeo do laboratório ou, na 3b-3, da análise de um
    usuário (`evento_id`), que leva a resposta junto quando é apagada (LT9)."""

    __tablename__ = "lab_resposta"
    __table_args__ = (
        CheckConstraint("num_nonnulls(extracao_id, evento_id) = 1", name="origem"),
        CheckConstraint(
            "sugestao_id IS NULL OR (extracao_id IS NOT NULL AND lutador_sugerido IS NOT NULL)", name="sugestao"
        ),
        CheckConstraint("lutador_sugerido IN (1, 2)", name="lutador_sugerido"),
        one_of("resposta", ANSWERS, "resposta"),
        CheckConstraint("lutador IN (1, 2)", name="lutador"),
        CheckConstraint("(resposta IN ('ippon', 'invalido')) = (lutador IS NOT NULL)", name="quem_golpeou"),
        one_of("tecnica", SUGGESTION_TECHNIQUES, "tecnica"),
        CheckConstraint("tecnica IS NULL OR lutador IS NOT NULL", name="tecnica_so_em_golpe"),
        CheckConstraint("substitui_id <> id", name="nao_substitui_a_si"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    extracao_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.lab_extracao.id"), index=True)
    # Nulo no golpe que o sistema não viu (LO8, 3b-4).
    sugestao_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.lab_sugestao.id"), index=True)
    evento_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.evento.id", ondelete="CASCADE"), index=True
    )
    # O instante e o lutador do golpe respondido: valem mesmo depois de refazer as sugestões (LS9).
    impacto_ms: Mapped[float] = mapped_column(Double, nullable=False)
    lutador_sugerido: Mapped[int | None] = mapped_column(Integer)
    resposta: Mapped[str] = mapped_column(Text, nullable=False)
    # Quem golpeou, se houve golpe; sem técnica, não deu para ver.
    lutador: Mapped[int | None] = mapped_column(Integer)
    tecnica: Mapped[str | None] = mapped_column(Text)
    # A resposta corrigida por esta; cada uma só pode ser corrigida uma vez.
    substitui_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.lab_resposta.id"), unique=True
    )
    revisor_id: Mapped[uuid.UUID] = mapped_column(Uuid, _usuario(), nullable=False)
    # A do momento da resposta (LO9).
    graduacao: Mapped[str | None] = mapped_column(Text)
    criada_em: Mapped[datetime] = created_at()


class LabAssistido(Base):
    """Quem assistiu ao vídeo inteiro à procura dos golpes que o sistema não viu (LS13; a tela vem na 3b-4)."""

    __tablename__ = "lab_assistido"
    __table_args__ = (_APP,)

    id: Mapped[uuid.UUID] = uuid_pk()
    extracao_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.lab_extracao.id"), nullable=False, index=True
    )
    revisor_id: Mapped[uuid.UUID] = mapped_column(Uuid, _usuario(), nullable=False)
    graduacao: Mapped[str | None] = mapped_column(Text)
    criada_em: Mapped[datetime] = created_at()
