"""Identidade: credenciais, MFA, sessões, tokens e limites de tentativas (F06-03, #108; decisões N1 e P2).

- **Segredos fora do perfil:** a senha (argon2id) e o segredo do MFA (cifrado com AES-GCM) ficam em `credencial`,
  separados de `usuario`.
- **Sem segredo em claro:** sessões, tokens de uso único e códigos de recuperação guardam só um hash; o token só
  existe no cookie ou no e-mail.
- **Limites:** `limite_tentativa` conta falhas por conta e por IP; o IP entra só como HMAC.
- **Administrador da plataforma** (F06-04, #110): `administrador_plataforma`, fora dos vínculos de dojo.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, LargeBinary, Text, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from senpai_backend.models.base import SCHEMA_APP, Base, created_at, one_of, sha256_check, uuid_pk

SESSION_STATES = ("pendente_mfa", "ativa")
TOKEN_PURPOSES = ("confirmacao_email", "recuperacao")

_APP = {"schema": SCHEMA_APP}


def _usuario_fk(*, primary_key: bool = False) -> Mapped[uuid.UUID]:
    return mapped_column(
        Uuid,
        ForeignKey(f"{SCHEMA_APP}.usuario.id"),
        nullable=False,
        primary_key=primary_key,
        index=not primary_key,
    )


class Credencial(Base):
    __tablename__ = "credencial"
    __table_args__ = (_APP,)

    usuario_id: Mapped[uuid.UUID] = _usuario_fk(primary_key=True)
    senha_hash: Mapped[str] = mapped_column(Text, nullable=False)
    senha_alterada_em: Mapped[datetime] = created_at()
    # Nonce (12 bytes) + texto cifrado. Preenchido no /mfa/configurar; vale só depois do /mfa/ativar.
    mfa_segredo_cifrado: Mapped[bytes | None] = mapped_column(LargeBinary)
    mfa_ativado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Último passo TOTP aceito: o mesmo código não vale duas vezes.
    mfa_ultimo_passo: Mapped[int | None] = mapped_column(BigInteger)


class CodigoRecuperacao(Base):
    __tablename__ = "codigo_recuperacao"
    __table_args__ = (sha256_check("codigo_hmac"), _APP)

    id: Mapped[uuid.UUID] = uuid_pk()
    usuario_id: Mapped[uuid.UUID] = _usuario_fk()
    codigo_hmac: Mapped[str] = mapped_column(Text, nullable=False)
    criado_em: Mapped[datetime] = created_at()
    usado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SessaoUsuario(Base):
    __tablename__ = "sessao_usuario"
    __table_args__ = (one_of("estado", SESSION_STATES, "estado"), sha256_check("token_sha256"), _APP)

    id: Mapped[uuid.UUID] = uuid_pk()
    usuario_id: Mapped[uuid.UUID] = _usuario_fk()
    token_sha256: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    estado: Mapped[str] = mapped_column(Text, nullable=False)
    tentativas_mfa: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    criada_em: Mapped[datetime] = created_at()
    ultimo_uso_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revogada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TokenUsoUnico(Base):
    __tablename__ = "token_uso_unico"
    __table_args__ = (one_of("finalidade", TOKEN_PURPOSES, "finalidade"), sha256_check("token_sha256"), _APP)

    id: Mapped[uuid.UUID] = uuid_pk()
    usuario_id: Mapped[uuid.UUID] = _usuario_fk()
    finalidade: Mapped[str] = mapped_column(Text, nullable=False)
    token_sha256: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    criado_em: Mapped[datetime] = created_at()
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    usado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LimiteTentativa(Base):
    """Falhas numa janela de tempo. Chave `conta:<uuid>` ou `ip:<hmac>`; nunca o IP nem o e-mail em claro."""

    __tablename__ = "limite_tentativa"
    __table_args__ = (_APP,)

    chave: Mapped[str] = mapped_column(Text, primary_key=True)
    janela_inicio: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    contagem: Mapped[int] = mapped_column(Integer, nullable=False)


class AdministradorPlataforma(Base):
    """Quem opera a plataforma (F06-04, #110; Q1). Só a linha de comando, com o usuário dono, grava aqui."""

    __tablename__ = "administrador_plataforma"
    __table_args__ = (_APP,)

    usuario_id: Mapped[uuid.UUID] = _usuario_fk(primary_key=True)
    concedido_em: Mapped[datetime] = created_at()
