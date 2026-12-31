"""Identidade: credenciais, MFA, sessões, tokens e limites de tentativas (F06-03, #108; decisões N1 e P2).

- **Segredos fora do perfil:** a senha (argon2id) e o segredo do MFA (cifrado com AES-GCM) ficam em `credencial`,
  separados de `usuario`.
- **Sem segredo em claro:** sessões, tokens de uso único e códigos de recuperação guardam só um hash; o token só
  existe no cookie ou no e-mail.
- **Limites:** `limite_tentativa` conta falhas por conta e por IP; o IP entra só como HMAC.
- **Administrador da plataforma** (F06-04, #110): `administrador_plataforma`, fora dos vínculos de dojo.
- **Celular confiável** (#287): `celular_confiavel` guarda a chave pública do celular que entra com a digital.
- **Validade do MFA** (#316): `navegador_confirmado` guarda onde o código já foi conferido; `ajuste_identidade`, o
  prazo escolhido pelo administrador.
- **Suspensão** (F06-08b, #126; V3): `suspensao` guarda o histórico das suspensões pela administração, com o motivo
  de uma lista fechada; `suspensa_por` nulo quer dizer linha de comando.
- **Exportação** (F06-07c2, #118; T8): `exportacao` guarda o arquivo ZIP cifrado de uma exportação, por 7 dias.
- **Responsável pelo menor** (F06-07c1, #118; T7): `responsavel` liga a conta do menor à de um adulto, confirmada pelo
  link enviado ao e-mail que o menor indicou. Guarda só o SHA-256 do token.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Text,
    Uuid,
    false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from senpai_backend.models.base import SCHEMA_APP, Base, created_at, one_of, sha256_check, uuid_pk

SESSION_STATES = ("pendente_mfa", "ativa")
# Como o segundo fator da sessão foi conferido (#287); nulo nas sessões antigas e nas abertas sem MFA.
# navegador: o código valia de um login anterior no mesmo navegador (#316).
SESSION_FACTORS = ("codigo", "recuperacao", "celular", "navegador")
# Maior prazo da validade do MFA, em horas (#316, MV3).
MFA_HOURS_MAX = 168
# cancelar_exclusao: link para desistir da exclusão da conta em 7 dias (F06-07c2, #118; T10).
TOKEN_PURPOSES = ("confirmacao_email", "recuperacao", "cancelar_exclusao")
# Motivos da suspensão pela administração (F06-08b, #126; V2): lista fechada, sem texto livre.
SUSPENSION_REASONS = ("seguranca", "uso_indevido", "pedido_do_titular")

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


class CelularConfiavel(Base):
    """Celular que entra com a senha e a digital (#287; proposta A6). Removido ou vencido, a linha fica no histórico."""

    __tablename__ = "celular_confiavel"
    __table_args__ = (
        CheckConstraint("length(nome) BETWEEN 1 AND 60", name="nome"),
        CheckConstraint("octet_length(chave_publica) = 91", name="chave_publica"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    usuario_id: Mapped[uuid.UUID] = _usuario_fk()
    nome: Mapped[str] = mapped_column(Text, nullable=False)
    # EC P-256 em SubjectPublicKeyInfo (DER).
    chave_publica: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    criado_em: Mapped[datetime] = created_at()
    ultimo_uso_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    removido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SessaoUsuario(Base):
    __tablename__ = "sessao_usuario"
    __table_args__ = (
        one_of("estado", SESSION_STATES, "estado"),
        one_of("fator", SESSION_FACTORS, "fator"),
        sha256_check("token_sha256"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    usuario_id: Mapped[uuid.UUID] = _usuario_fk()
    token_sha256: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    estado: Mapped[str] = mapped_column(Text, nullable=False)
    tentativas_mfa: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    criada_em: Mapped[datetime] = created_at()
    ultimo_uso_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revogada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fator: Mapped[str | None] = mapped_column(Text)
    # Na sessão, o celular que a abriu ou que ela registrou; na pré-sessão, o do desafio.
    celular_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.celular_confiavel.id"), index=True
    )
    desafio: Mapped[str | None] = mapped_column(Text)
    desafio_expira_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class NavegadorConfirmado(Base):
    """Navegador em que a pessoa conferiu o código do MFA (#316). O prazo não fica aqui: vale o de agora."""

    __tablename__ = "navegador_confirmado"
    __table_args__ = (sha256_check("token_sha256"), _APP)

    id: Mapped[uuid.UUID] = uuid_pk()
    usuario_id: Mapped[uuid.UUID] = _usuario_fk()
    token_sha256: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    confirmado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    encerrado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AjusteIdentidade(Base):
    """Uma linha só, criada pela migração (#316). Todos leem; só o administrador da plataforma altera (RLS)."""

    __tablename__ = "ajuste_identidade"
    __table_args__ = (
        CheckConstraint("id = 1", name="linha_unica"),
        CheckConstraint(f"validade_mfa_h BETWEEN 0 AND {MFA_HOURS_MAX}", name="validade_mfa_h"),
        _APP,
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False, server_default=text("1"))
    # 0: o código é pedido em todo login.
    validade_mfa_h: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("24"))
    alterado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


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


class Suspensao(Base):
    """Suspensão de uma conta pela administração (F06-08b, #126; V2 a V6). Uma aberta por conta."""

    __tablename__ = "suspensao"
    __table_args__ = (
        one_of("motivo", SUSPENSION_REASONS, "motivo"),
        CheckConstraint("reativada_em IS NULL OR reativada_em >= suspensa_em", name="reativada_depois"),
        CheckConstraint("reativada_por IS NULL OR reativada_em IS NOT NULL", name="reativacao_completa"),
        Index("uq_suspensao_aberta", "usuario_id", unique=True, postgresql_where=text("reativada_em IS NULL")),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    usuario_id: Mapped[uuid.UUID] = _usuario_fk()
    motivo: Mapped[str] = mapped_column(Text, nullable=False)
    suspensa_por: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.usuario.id"))
    suspensa_em: Mapped[datetime] = created_at()
    reativada_por: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.usuario.id"))
    reativada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Responsavel(Base):
    """Pedido e vínculo de responsável legal de um menor (F06-07c1, #118; T7).

    O menor indica o e-mail no cadastro. Quando ele confirma o próprio e-mail, o pedido ganha um token, enviado ao
    responsável; a confirmação exige uma conta adulta, com MFA, desse e-mail. O vínculo termina (`encerrado_em`)
    quando o menor atinge a idade mínima.
    """

    __tablename__ = "responsavel"
    __table_args__ = (
        sha256_check("token_sha256"),
        CheckConstraint("email = lower(email)", name="email_minusculo"),
        CheckConstraint("(token_sha256 IS NULL) = (expira_em IS NULL)", name="token_completo"),
        CheckConstraint("(confirmado_em IS NULL) = (responsavel_id IS NULL)", name="confirmacao_completa"),
        CheckConstraint("responsavel_id IS NULL OR responsavel_id <> menor_id", name="outra_conta"),
        CheckConstraint("encerrado_em IS NULL OR encerrado_em >= criado_em", name="periodo"),
        # Um pedido ou vínculo vigente por menor.
        Index("uq_responsavel_vigente", "menor_id", unique=True, postgresql_where=text("encerrado_em IS NULL")),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    menor_id: Mapped[uuid.UUID] = _usuario_fk()
    email: Mapped[str] = mapped_column(Text, nullable=False)
    token_sha256: Mapped[str | None] = mapped_column(Text, unique=True)
    expira_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    responsavel_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.usuario.id"), index=True)
    confirmado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    encerrado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    criado_em: Mapped[datetime] = created_at()


class Exportacao(Base):
    """Exportação dos dados de um titular (F06-07c2, #118; T8).

    Criada com a tarefa da fila; o trabalhador grava o ZIP cifrado e preenche `storage_ref`, `sha256` (do ZIP em
    claro) e `tamanho_bytes`. Vale até `expira_em` (7 dias); a limpeza apaga o arquivo e preenche `apagada_em`.
    `solicitante_id` é o titular, ou o responsável quando ele pede pelo menor.
    """

    __tablename__ = "exportacao"
    __table_args__ = (
        sha256_check("sha256"),
        CheckConstraint(
            "storage_ref IS NULL OR (sha256 IS NOT NULL AND tamanho_bytes >= 0 AND concluida_em IS NOT NULL "
            "AND expira_em > concluida_em)",
            name="arquivo_completo",
        ),
        CheckConstraint("apagada_em IS NULL OR storage_ref IS NULL", name="apagada_sem_arquivo"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    titular_id: Mapped[uuid.UUID] = _usuario_fk()
    solicitante_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.usuario.id"), nullable=False)
    tarefa_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.tarefa.id"), nullable=False, unique=True
    )
    incluir_midia: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    storage_ref: Mapped[str | None] = mapped_column(Text)
    sha256: Mapped[str | None] = mapped_column(Text)
    tamanho_bytes: Mapped[int | None] = mapped_column(BigInteger)
    concluida_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expira_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    apagada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    criada_em: Mapped[datetime] = created_at()
