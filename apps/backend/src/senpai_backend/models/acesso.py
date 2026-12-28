"""Perfis de acesso e as permissões de cada um, schema `app` (#281, etapa 4b; decisões PC1 a PC12).

- **Da plataforma, não de um dojo** (PC3): sem `dojo_id`. Todos leem, porque a regra é conferida em cada pedido; só o
  administrador altera (RLS).
- **`perfil_acesso`:** um perfil parte de um papel do dojo (`papel_base`) e só restringe o que esse papel já pode
  (PC2). Os dois do sistema, Sensei e Gestor, vêm na migração; os outros, o administrador cria (etapa 4c). O vínculo e o
  convite apontam o perfil criado, com o papel dele; sem perfil, vale o do sistema (PD1). Excluir só arquiva (PD4).
- **`perfil_permissao`:** uma linha por permissão do perfil. Sem linha, a permissão está desligada.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Text, UniqueConstraint, Uuid, func, text
from sqlalchemy.orm import Mapped, mapped_column

from senpai_backend.models.base import SCHEMA_APP, Base, created_at, one_of, uuid_pk

PROFILE_ROLES = ("gestor", "professor")
PROFILE_NAME_MAX = 60
PERMISSIONS = (
    "convidar",
    "criar_atividades",
    "escrever_metas",
    "gerir_membros",
    "renomear_dojo",
    "revisar_golpes",
    "ver_analises",
    "ver_email",
    "ver_membros",
)
# Criados pela migração, com estes UUIDs fixos.
SENSEI_ID = uuid.UUID("00000000-0000-4000-8000-000000000011")
GESTOR_ID = uuid.UUID("00000000-0000-4000-8000-000000000012")

_APP = {"schema": SCHEMA_APP}


class PerfilAcesso(Base):
    __tablename__ = "perfil_acesso"
    __table_args__ = (
        one_of("papel_base", PROFILE_ROLES, "papel_base"),
        CheckConstraint(f"length(nome) BETWEEN 1 AND {PROFILE_NAME_MAX}", name="nome"),
        # Alvo da chave do vínculo e do convite, que leva o papel junto.
        UniqueConstraint("id", "papel_base", name="uq_perfil_acesso_id_papel_base"),
        CheckConstraint("NOT (sistema AND arquivado_em IS NOT NULL)", name="sistema"),
        Index(
            "uq_perfil_acesso_nome",
            func.lower(text("nome")),
            unique=True,
            postgresql_where=text("arquivado_em IS NULL"),
        ),
        Index("uq_perfil_acesso_sistema", "papel_base", unique=True, postgresql_where=text("sistema")),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    nome: Mapped[str] = mapped_column(Text, nullable=False)
    papel_base: Mapped[str] = mapped_column(Text, nullable=False)
    sistema: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    criado_em: Mapped[datetime] = created_at()
    arquivado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PerfilPermissao(Base):
    __tablename__ = "perfil_permissao"
    __table_args__ = (one_of("permissao", PERMISSIONS, "permissao"), _APP)

    perfil_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.perfil_acesso.id"), primary_key=True)
    permissao: Mapped[str] = mapped_column(Text, primary_key=True)
    ligada: Mapped[bool] = mapped_column(Boolean, nullable=False)
    # Nulo enquanto ninguém mudou. Quem mudou fica só na auditoria.
    alterada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
