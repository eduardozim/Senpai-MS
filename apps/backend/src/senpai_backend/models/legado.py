"""Importação do legado, schema `legado` (F05-03, #90; ERD da F05-01, seção 2).

- **Sem perda de campo** (G2): cada registro guarda o original completo em `jsonb`, com arquivo, posição e SHA-256.
- **Chave idempotente:** `(arquivo, posicao, sha256)`; o `id` do legado não serve, porque se repete (achado L1).
- **Tabelas tipadas** (decisão I2): só as 5 famílias grandes e **sem colunas pessoais**. Nomes de revisores,
  kenshis, notas e textos livres ficam só no `original` (G3).
- **Datas:** `timestamptz`. As do legado sem fuso são lidas como America/Sao_Paulo pelo importador (L4).
- **Imutável:** os registros não aceitam `UPDATE` (trigger da migração, I4); o `DELETE` fica para o rollback por lote.
- **Configuração** (`config/`): registros comuns, com a versão vigente na view `legado.configuracao_vigente` (I3).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from senpai_backend.models.base import SCHEMA_APP, SCHEMA_LEGADO, Base, created_at, one_of, sha256_check, uuid_pk

BATCH_MODES = ("dry-run", "real")
BATCH_STATES = ("em_andamento", "concluido", "revertido", "falhou")
RECORD_ORIGINS = ("legado", "internet")
RETENTION_STATES = ("pendente_politica",)
UNKNOWN_LICENSE = "desconhecida"

_LEGADO = {"schema": SCHEMA_LEGADO}


class LoteImportacao(Base):
    __tablename__ = "lote_importacao"
    __table_args__ = (
        one_of("modo", BATCH_MODES, "modo"),
        one_of("situacao", BATCH_STATES, "situacao"),
        CheckConstraint("concluido_em IS NULL OR concluido_em >= iniciado_em", name="periodo"),
        _LEGADO,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    modo: Mapped[str] = mapped_column(Text, nullable=False)
    commit_legado: Mapped[str] = mapped_column(Text, nullable=False)
    # SHA-256 de cada arquivo de origem: {"data/feedback_dataset.json": "<hex>", ...}.
    sha256_arquivos: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    situacao: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'em_andamento'"))
    # Por arquivo: lidos, importados, repetidos e rejeitados (reconciliação).
    contagens: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    iniciado_em: Mapped[datetime] = created_at()
    concluido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RegistroLegado(Base):
    __tablename__ = "registro_legado"
    __table_args__ = (
        UniqueConstraint("arquivo", "posicao", "sha256"),
        sha256_check(),
        one_of("origem", RECORD_ORIGINS, "origem"),
        one_of("retencao", RETENTION_STATES, "retencao"),
        # Material da internet: licença desconhecida e bloqueado para treino (ADR 0003).
        CheckConstraint(
            f"origem <> 'internet' OR (licenca = '{UNKNOWN_LICENSE}' AND bloqueado_treino)", name="internet_bloqueado"
        ),
        _LEGADO,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    lote_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_LEGADO}.lote_importacao.id"), nullable=False, index=True
    )
    # Sempre o dojo técnico (G1).
    dojo_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.dojo.id"), nullable=False)
    # Caminho relativo a legacy/streamlit, como data/feedback_dataset.json.
    arquivo: Mapped[str] = mapped_column(Text, nullable=False)
    # Índice na lista, chave do mapa ou "$" para o documento inteiro.
    posicao: Mapped[str] = mapped_column(Text, nullable=False)
    # Do conteúdo canônico do registro.
    sha256: Mapped[str] = mapped_column(Text, nullable=False)
    original: Mapped[Any] = mapped_column(JSONB, nullable=False)
    origem: Mapped[str] = mapped_column(Text, nullable=False)
    licenca: Mapped[str] = mapped_column(Text, nullable=False)
    bloqueado_treino: Mapped[bool] = mapped_column(Boolean, nullable=False)
    dado_pessoal: Mapped[bool] = mapped_column(Boolean, nullable=False)
    retencao: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'pendente_politica'"))
    criado_em: Mapped[datetime] = created_at()


class RejeicaoImportacao(Base):
    """Registro rejeitado: arquivo, posição e motivo, nunca o conteúdo."""

    __tablename__ = "rejeicao_importacao"
    __table_args__ = (_LEGADO,)

    id: Mapped[uuid.UUID] = uuid_pk()
    lote_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_LEGADO}.lote_importacao.id"), nullable=False, index=True
    )
    arquivo: Mapped[str] = mapped_column(Text, nullable=False)
    posicao: Mapped[str] = mapped_column(Text, nullable=False)
    motivo: Mapped[str] = mapped_column(Text, nullable=False)
    criado_em: Mapped[datetime] = created_at()


def _registro_pk() -> Mapped[uuid.UUID]:
    # 1:1 com o registro; some junto no rollback por lote.
    return mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_LEGADO}.registro_legado.id", ondelete="CASCADE"), primary_key=True
    )


class RevisaoGolpe(Base):
    """`data/feedback_dataset.json`: revisões de golpes."""

    __tablename__ = "revisao_golpe"
    __table_args__ = (CheckConstraint("instante_video_ms IS NULL OR instante_video_ms >= 0", name="instante"), _LEGADO)

    registro_id: Mapped[uuid.UUID] = _registro_pk()
    id_legado: Mapped[str] = mapped_column(Text, nullable=False)
    id_evento: Mapped[str | None] = mapped_column(Text)
    perfil: Mapped[str | None] = mapped_column(Text)
    rotulo: Mapped[str | None] = mapped_column(Text)
    categoria_decisao: Mapped[str | None] = mapped_column(Text)
    golpe: Mapped[str | None] = mapped_column(Text)
    # Posição no vídeo; no legado, texto MM:SS.mmm em "timestamp" (achado L5).
    instante_video_ms: Mapped[int | None] = mapped_column(Integer)
    nota_total: Mapped[Decimal | None] = mapped_column(Numeric)
    dan_revisor: Mapped[int | None] = mapped_column(Integer)
    decisao_shinpan: Mapped[bool | None] = mapped_column(Boolean)
    revisado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    editado: Mapped[bool | None] = mapped_column(Boolean)
    incluido: Mapped[bool | None] = mapped_column(Boolean)


class Curadoria(Base):
    """`data/active_learning_curated_history.json`: dúvidas de golpes curadas."""

    __tablename__ = "curadoria"
    __table_args__ = (_LEGADO,)

    registro_id: Mapped[uuid.UUID] = _registro_pk()
    # Sem unicidade: há 2 ids repetidos no legado (achado L1).
    id_legado: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    registrado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    golpe: Mapped[str | None] = mapped_column(Text)
    confianca: Mapped[Decimal | None] = mapped_column(Numeric)
    incerteza: Mapped[Decimal | None] = mapped_column(Numeric)
    prioridade: Mapped[Decimal | None] = mapped_column(Numeric)
    tipo_duvida: Mapped[str | None] = mapped_column(Text)
    perfil: Mapped[str | None] = mapped_column(Text)
    situacao: Mapped[str | None] = mapped_column(Text)
    decisao: Mapped[str | None] = mapped_column(Text)
    rotulo_curado: Mapped[str | None] = mapped_column(Text)
    dan_curador: Mapped[int | None] = mapped_column(Integer)
    curado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    instante_golpe_s: Mapped[Decimal | None] = mapped_column(Numeric)
    clip_removido: Mapped[bool | None] = mapped_column(Boolean)


class Rotulo(Base):
    """`data/label_bank.json`: rótulos por vídeo."""

    __tablename__ = "rotulo"
    __table_args__ = (
        # O "value" do legado é booleano ou texto (achado L2): no máximo um dos dois.
        CheckConstraint("num_nonnulls(valor_bool, valor_texto) <= 1", name="um_valor"),
        _LEGADO,
    )

    registro_id: Mapped[uuid.UUID] = _registro_pk()
    id_legado: Mapped[str] = mapped_column(Text, nullable=False)
    origem: Mapped[str | None] = mapped_column(Text)
    valor_bool: Mapped[bool | None] = mapped_column(Boolean)
    valor_texto: Mapped[str | None] = mapped_column(Text)
    instante_s: Mapped[Decimal | None] = mapped_column(Numeric)
    confianca: Mapped[Decimal | None] = mapped_column(Numeric)
    peso_revisor: Mapped[Decimal | None] = mapped_column(Numeric)
    decisao_shinpan: Mapped[bool | None] = mapped_column(Boolean)
    golpe: Mapped[str | None] = mapped_column(Text)
    nota_total: Mapped[Decimal | None] = mapped_column(Numeric)
    criado_em_legado: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    atualizado_em_legado: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OtimizacaoPerfil(Base):
    """`data/training_history.json`: rodadas de otimização de perfis."""

    __tablename__ = "otimizacao_perfil"
    __table_args__ = (_LEGADO,)

    registro_id: Mapped[uuid.UUID] = _registro_pk()
    id_legado: Mapped[str] = mapped_column(Text, nullable=False)
    registrado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dan_revisor: Mapped[int | None] = mapped_column(Integer)
    decisao_shinpan: Mapped[bool | None] = mapped_column(Boolean)
    perfil: Mapped[str | None] = mapped_column(Text)
    quantidade_itens: Mapped[int | None] = mapped_column(Integer)
    decisao_curadoria: Mapped[str | None] = mapped_column(Text)
    situacao: Mapped[str | None] = mapped_column(Text)
    metodo: Mapped[str | None] = mapped_column(Text)
    f1: Mapped[Decimal | None] = mapped_column(Numeric)
    acuracia: Mapped[Decimal | None] = mapped_column(Numeric)
    reducao_perda_pct: Mapped[Decimal | None] = mapped_column(Numeric)


class VideoInternet(Base):
    """`data/internet/catalogo.json`: vídeos da internet. Licença e bloqueio ficam no `registro_legado` (ADR 0003)."""

    __tablename__ = "video_internet"
    __table_args__ = (CheckConstraint("duracao_s IS NULL OR duracao_s >= 0", name="duracao"), _LEGADO)

    registro_id: Mapped[uuid.UUID] = _registro_pk()
    id_legado: Mapped[str] = mapped_column(Text, nullable=False)
    duracao_s: Mapped[int | None] = mapped_column(Integer)
    situacao: Mapped[str | None] = mapped_column(Text)
    modalidade_titulo: Mapped[str | None] = mapped_column(Text)
    encontrado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    baixado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


TYPED_TABLES = (RevisaoGolpe, Curadoria, Rotulo, OtimizacaoPerfil, VideoInternet)
