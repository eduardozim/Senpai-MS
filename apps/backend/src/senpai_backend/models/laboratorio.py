"""Laboratório de IA, schema `app` (F09-02, #278; decisões LC1 a LC7).

- **Fora dos dojos** (LC1): nenhuma das tabelas tem `dojo_id`. O RLS só mostra as linhas ao administrador da
  plataforma (LC2).
- **`lab_licenca` não se edita:** o `senpai_app` só pode gravar a retirada. Corrigir ou renovar é registrar outra.
- **`lab_video`:** só o registro; o arquivo fica na pasta do responsável (LB3). A licença tem de ser da mesma fonte,
  o que a chave estrangeira composta garante.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from senpai_backend.models.base import SCHEMA_APP, Base, created_at, one_of, sha256_check, uuid_pk

SOURCE_KINDS = ("youtube", "propria")
VIDEO_PURPOSES = ("treino", "referencia")
SOURCE_NAME_MAX = 200
SOURCE_ADDRESS_MAX = 300
LICENSE_REF_MAX = 200
YOUTUBE_ID_PATTERN = "^[A-Za-z0-9_-]{11}$"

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
