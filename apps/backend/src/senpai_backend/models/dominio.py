"""Domínio do produto, schema `app` (F05-03, #90; ERD da F05-01, seção 1).

- **Tenant:** toda tabela com dado de dojo tem `dojo_id` obrigatório, com RLS desde a F06-04 (#110; decisões I5 e N3).
- **Revisões humanas** são linhas novas: `avaliacao` não aceita `UPDATE` (trigger da migração; PR-04).
- **Reprocessamento** cria outra `analise`, sem sobrescrever (PR-07). Desde a F06-06 (#114), cada análise aponta os
  keypoints de que saiu (`pose_id`).
- **Fila** (F06-06; S1 a S5): `tarefa`, com RLS como o resto do conteúdo de dojo.
- **Compartilhamento** (F06-07a, #116; T1 a T3): o kendoca concede a leitura das próprias análises a um professor ou
  gestor do dojo; a revisão humana guarda a decisão e a graduação de quem revisou, sem `UPDATE`.
- **Ensino** (F06-07b, #117; T5): atividades do dojo, metas por aluno e pareceres do professor. O parecer não aceita
  `UPDATE`: corrigir é escrever outro.
- **Consentimentos** (F06-07c1, #118; T6 e T7): cada consentimento guarda a versão do termo aceito e há no máximo um
  vigente por titular, dojo e finalidade. O vídeo guarda o consentimento de serviço e a versão da declaração sobre
  terceiros filmados.
- **Exportação e exclusão** (F06-07c2, #118; T8 e T10): tarefas da conta, sem dojo, na mesma fila. A exclusão apaga
  os dados do titular por uma função do banco e deixa a linha do usuário anonimizada.
- **IA da preparação física** (SenpAI Mobile A3 + A4, Senpai_Mobile_Android#3; ADR 0013): tarefas `ia-ficha` e
  `ia-leitura`, da conta, com o resultado na própria tarefa por 24 h; fotos de ficha em `preparacao_foto`, apagadas
  depois da leitura.
- **Identidade:** `usuario` guarda o perfil; senha, MFA e sessões ficam em `models/identidade.py` (F06-03, #108).
- **Graduação** (#173; ADR 0014): código de uma lista fechada, atribuído pelo gestor do dojo ou pelo administrador.
  Nulo quer dizer "não informada".
- **Transmissão ao vivo** (F08-06a, #223; L3 a L8): cada câmera da sessão manda os keypoints por WebSocket; a linha
  guarda a posição da transmissão e as métricas, e os quadros ficam em pedaços no armazenamento até o fim.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from senpai_backend.models.acesso import GESTOR_ID, SENSEI_ID
from senpai_backend.models.base import SCHEMA_APP, Base, created_at, one_of, sha256_check, uuid_pk

# Dojo técnico que recebe o histórico do legado (decisão G1). Criado pela migração, com este UUID fixo.
LEGACY_DOJO_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
LEGACY_DOJO_NAME = "Legado v0.4.2.0"

DOJO_TYPES = ("real", "tecnico_legado")
# Papéis no dojo. O administrador é papel da plataforma, em `administrador_plataforma` (F06-04, #110; Q1).
ROLES = ("gestor", "professor", "kendoca")
LINK_STATES = ("pendente", "ativo", "encerrado")
SESSION_TYPES = ("luta", "treino")
# Lado do kendoca na luta (#194): nulo quer dizer "não sei", e é o único valor no treino.
SESSION_SIDES = ("AKA", "SHIRO")
VIDEO_ORIGINS = ("proprio", "internet", "legado")
# Envio em três passos (F06-05, #112; R3): pendente até conferir o arquivo; expirado se o envio for abandonado.
VIDEO_STATES = ("pendente", "disponivel", "descartado", "expirado")
VIDEO_MEDIA_TYPES = ("video/mp4", "video/webm")
# Sessão com vários vídeos (F08-03, #211): até 4 vídeos, na luta e no treino (D1, revista em #213, como na EE11);
# deslocamento de até 10 minutos.
VIDEOS_PER_SESSION = 4
VIDEO_OFFSET_MAX_MS = 600_000
# A análise fundida dos ângulos da luta (F08-05a, #219) não tem vídeo nem pose próprios.
FUSED_MATCH_SCHEMA = "fused-match-analysis.v1"
ANALYSIS_SCHEMAS = ("match-analysis.v1", "training-analysis.v1", FUSED_MATCH_SCHEMA)
EVALUATION_SCHEMAS = ("strike-evaluation.v2",)
FEATURE_ENVELOPES = ("feature-envelope.v1",)
VERDICTS = ("VALIDO", "INVALIDO", "INCONCLUSIVO")
CONSENT_PURPOSES = ("servico", "treino", "preparacao-ia")
# Finalidades da própria pessoa, fora de dojo (SenpAI Mobile A2, Senpai_Mobile_Android#2; ADR 0012): ficam com `dojo_id` nulo.
PERSONAL_PURPOSES = ("preparacao-ia",)
DOJO_PURPOSES = tuple(f for f in CONSENT_PURPOSES if f not in PERSONAL_PURPOSES)
# pendente_email: cadastrada, sem confirmar o e-mail. suspensa: bloqueada pela administração (F06-04).
# pendente_responsavel: menor de idade esperando o responsável confirmar. suspensa_responsavel: o responsável revogou o
# consentimento de serviço (F06-07c1, #118; T7).
# exclusao_pendente: a exclusão foi pedida e pode ser cancelada em 7 dias. excluida: dados apagados, linha anonimizada
# (F06-07c2, #118; T10).
USER_STATES = (
    "pendente_email",
    "pendente_responsavel",
    "ativa",
    "suspensa",
    "suspensa_responsavel",
    "exclusao_pendente",
    "excluida",
)
# Graduação (#173; ADR 0014): sem graduação, do 6º ao 1º Kyu e do 1º ao 10º Dan. Nulo: não informada.
GRADES = ("sem", *(f"kyu{n}" for n in range(6, 0, -1)), *(f"dan{n}" for n in range(1, 11)))
# Fila (F06-06, #114; S1 a S5).
# Exportação e exclusão são da conta, sem dojo (F06-07c2, #118). As de IA da preparação física também (ADR 0013).
IA_TASK_KINDS = ("ia-ficha", "ia-leitura")
TASK_KINDS = ("analise", "exportacao", "exclusao", *IA_TASK_KINDS)
TASK_STATES = ("pendente", "executando", "concluida", "falhou", "cancelada")
TASK_FINAL_STATES = ("concluida", "falhou", "cancelada")
REVIEW_DECISIONS = ("confirma", "discorda", "falso_positivo")
REVIEW_NOTES_MAX = 2000
GOAL_STATES = ("aberta", "concluida", "cancelada")
OPINION_KINDS = ("avaliacao", "feedback")
TITLE_MAX = 200
TEXT_MAX = 4000
TERM_VERSION_MAX = 40
# Fotos de ficha da preparação física (ADR 0013): pendente até conferir o arquivo; apagada depois da leitura;
# expirada se o envio for abandonado.
PHOTO_STATES = ("pendente", "enviada", "apagada", "expirada")
PHOTO_MEDIA_TYPES = ("image/jpeg", "image/png", "image/webp")
# Transmissão ao vivo (F08-06a, #223; L3, L4 e L8): até 4 abertas por sessão; sem mensagem por 10 minutos, é
# abandonada e os pedaços são apagados.
TRANSMISSION_STATES = ("aberta", "concluida", "cancelada", "abandonada", "falhou")
TRANSMISSIONS_PER_SESSION = 4
TRANSMISSION_IDLE_MINUTES = 10

_APP = {"schema": SCHEMA_APP}


def _dojo_fk() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.dojo.id"), nullable=False, index=True)


class Dojo(Base):
    __tablename__ = "dojo"
    __table_args__ = (
        one_of("tipo", DOJO_TYPES, "tipo"),
        # O dojo técnico do legado é sempre privado e somente leitura (G1).
        CheckConstraint("tipo <> 'tecnico_legado' OR (privado AND somente_leitura)", name="tecnico_legado_fechado"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    nome: Mapped[str] = mapped_column(Text, nullable=False)
    tipo: Mapped[str] = mapped_column(Text, nullable=False)
    privado: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    somente_leitura: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    criado_em: Mapped[datetime] = created_at()


class Usuario(Base):
    """Perfil da conta. O e-mail fica em minúsculas, como o cadastro o normaliza (F06-03, #108)."""

    __tablename__ = "usuario"
    __table_args__ = (
        UniqueConstraint("email"),
        CheckConstraint("email = lower(email)", name="email_minusculo"),
        one_of("situacao", USER_STATES, "situacao"),
        one_of("graduacao", GRADES, "graduacao"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    email: Mapped[str] = mapped_column(Text, nullable=False)
    nome: Mapped[str] = mapped_column(Text, nullable=False)
    graduacao: Mapped[str | None] = mapped_column(Text)
    # Exigida no cadastro (decisão N8): menores só com o responsável (F06-07).
    data_nascimento: Mapped[date] = mapped_column(Date, nullable=False)
    situacao: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'pendente_email'"))
    email_confirmado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    criado_em: Mapped[datetime] = created_at()
    atualizado_em: Mapped[datetime] = created_at()


def _perfil(tabela: str) -> tuple[ForeignKeyConstraint, CheckConstraint]:
    """O perfil criado pelo administrador (#281, etapa 4c; PD1), do mesmo papel; nulo é o original, Sensei ou Gestor."""
    return (
        ForeignKeyConstraint(
            ["perfil_id", "papel"],
            [f"{SCHEMA_APP}.perfil_acesso.id", f"{SCHEMA_APP}.perfil_acesso.papel_base"],
            name=f"fk_{tabela}_perfil_id",
        ),
        CheckConstraint(f"perfil_id NOT IN ('{SENSEI_ID}', '{GESTOR_ID}')", name="perfil_derivado"),
    )


class VinculoDojo(Base):
    __tablename__ = "vinculo_dojo"
    __table_args__ = (
        one_of("papel", ROLES, "papel"),
        one_of("situacao", LINK_STATES, "situacao"),
        CheckConstraint("encerrado_em IS NULL OR encerrado_em >= criado_em", name="periodo"),
        # Um só dojo ativo por kendoca (PR-04) e um vínculo vigente por usuário, dojo e papel (F06-04, Q7).
        Index(
            "uq_vinculo_dojo_kendoca_ativo",
            "usuario_id",
            unique=True,
            postgresql_where=text("papel = 'kendoca' AND situacao = 'ativo'"),
        ),
        Index(
            "uq_vinculo_dojo_papel_vigente",
            "usuario_id",
            "dojo_id",
            "papel",
            unique=True,
            postgresql_where=text("situacao IN ('pendente', 'ativo')"),
        ),
        *_perfil("vinculo_dojo"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    usuario_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.usuario.id"), nullable=False, index=True
    )
    dojo_id: Mapped[uuid.UUID] = _dojo_fk()
    papel: Mapped[str] = mapped_column(Text, nullable=False)
    perfil_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, index=True)
    situacao: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'pendente'"))
    criado_em: Mapped[datetime] = created_at()
    encerrado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Convite(Base):
    """Convite para um dojo (F06-04, #110; Q6): token de uso único, guardado só como SHA-256."""

    __tablename__ = "convite"
    __table_args__ = (
        one_of("papel", ROLES, "papel"),
        sha256_check("token_sha256"),
        UniqueConstraint("token_sha256"),
        CheckConstraint("email = lower(email)", name="email_minusculo"),
        CheckConstraint("expira_em > criado_em", name="validade"),
        CheckConstraint("aceito_em IS NULL OR revogado_em IS NULL", name="aceito_ou_revogado"),
        CheckConstraint("(aceito_em IS NULL) = (aceito_por IS NULL)", name="aceite_completo"),
        *_perfil("convite"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    dojo_id: Mapped[uuid.UUID] = _dojo_fk()
    email: Mapped[str] = mapped_column(Text, nullable=False)
    papel: Mapped[str] = mapped_column(Text, nullable=False)
    perfil_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, index=True)
    token_sha256: Mapped[str] = mapped_column(Text, nullable=False)
    criado_por: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.usuario.id"), nullable=False)
    criado_em: Mapped[datetime] = created_at()
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    aceito_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    aceito_por: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.usuario.id"))
    revogado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SessaoAnalise(Base):
    __tablename__ = "sessao_analise"
    __table_args__ = (
        one_of("tipo", SESSION_TYPES, "tipo"),
        one_of("lado", SESSION_SIDES, "lado"),
        CheckConstraint("lado IS NULL OR tipo = 'luta'", name="lado_so_em_luta"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    dojo_id: Mapped[uuid.UUID] = _dojo_fk()
    tipo: Mapped[str] = mapped_column(Text, nullable=False)
    criada_por: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.usuario.id"))
    inicio: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Aka ou Shiro de verdade, como na análise já corrigida (F07-06a): o titular escolhe e pode mudar (#194).
    lado: Mapped[str | None] = mapped_column(Text)
    criado_em: Mapped[datetime] = created_at()


class Consentimento(Base):
    __tablename__ = "consentimento"
    __table_args__ = (
        one_of("finalidade", CONSENT_PURPOSES, "finalidade"),
        CheckConstraint("revogado_em IS NULL OR revogado_em >= concedido_em", name="periodo"),
        CheckConstraint(f"length(versao_termo) BETWEEN 1 AND {TERM_VERSION_MAX}", name="versao_termo"),
        CheckConstraint("responsavel_id IS NULL OR responsavel_id <> titular_id", name="responsavel"),
        # As finalidades de dojo exigem o dojo; as pessoais ficam sem (A2, Senpai_Mobile_Android#2; ADR 0012).
        CheckConstraint("(finalidade IN ('servico', 'treino')) = (dojo_id IS NOT NULL)", name="dojo"),
        # No máximo um vigente por titular, dojo e finalidade (F06-07c1, #118; T6).
        Index(
            "uq_consentimento_vigente",
            "titular_id",
            "dojo_id",
            "finalidade",
            unique=True,
            postgresql_where=text("revogado_em IS NULL"),
        ),
        # E um pessoal vigente por titular e finalidade: no índice acima, dois `dojo_id` nulos não colidem.
        Index(
            "uq_consentimento_pessoal_vigente",
            "titular_id",
            "finalidade",
            unique=True,
            postgresql_where=text("dojo_id IS NULL AND revogado_em IS NULL"),
        ),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    # Nulo só nos consentimentos pessoais (A2, Senpai_Mobile_Android#2).
    dojo_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.dojo.id"), index=True)
    titular_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.usuario.id"), nullable=False, index=True
    )
    # Serviço e treino são consentimentos separados (PR-05).
    finalidade: Mapped[str] = mapped_column(Text, nullable=False)
    # Responsável legal, quando o titular é menor de idade.
    responsavel_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.usuario.id"))
    # Versão do termo aceito (F06-07c1, #118; T6). Os termos ainda são rascunho, sem validação jurídica (N8).
    versao_termo: Mapped[str] = mapped_column(Text, nullable=False)
    concedido_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revogado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PreparacaoBackup(Base):
    """O documento `senpai.treino` do app SenpAI Mobile, um por usuário (A2, Senpai_Mobile_Android#2; ADR 0012).

    O servidor não interpreta o conteúdo (o app valida ao importar). `versao` sobe a cada gravação e é o `ETag` do
    controle de concorrência. Só o dono lê e grava (RLS); só a exclusão do titular apaga.
    """

    __tablename__ = "preparacao_backup"
    __table_args__ = (
        CheckConstraint("versao >= 1", name="versao"),
        CheckConstraint("tamanho_bytes > 0", name="tamanho"),
        sha256_check(),
        _APP,
    )

    usuario_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.usuario.id"), primary_key=True)
    versao: Mapped[int] = mapped_column(Integer, nullable=False)
    documento: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    tamanho_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(Text, nullable=False)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PreparacaoFoto(Base):
    """Foto de ficha de treino enviada pelo app para a leitura com IA (A3, Senpai_Mobile_Android#3; ADR 0013).

    O arquivo existe só entre o envio e o fim da leitura (ou 24 h): depois, `storage_ref` fica nulo e a linha fica
    como registro. Só o dono lê e grava (RLS); só a exclusão do titular apaga a linha.
    """

    __tablename__ = "preparacao_foto"
    __table_args__ = (
        one_of("situacao", PHOTO_STATES, "situacao"),
        one_of("tipo_midia", PHOTO_MEDIA_TYPES, "tipo_midia"),
        sha256_check(),
        CheckConstraint("tamanho_bytes > 0", name="tamanho"),
        CheckConstraint("(situacao = 'enviada') = (storage_ref IS NOT NULL)", name="arquivo"),
        CheckConstraint("(situacao = 'pendente') = (enviada_em IS NULL AND apagada_em IS NULL)", name="envio"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    usuario_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.usuario.id"), nullable=False, index=True
    )
    sha256: Mapped[str] = mapped_column(Text, nullable=False)
    tamanho_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    tipo_midia: Mapped[str] = mapped_column(Text, nullable=False)
    situacao: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'pendente'"))
    storage_ref: Mapped[str | None] = mapped_column(Text)
    criada_em: Mapped[datetime] = created_at()
    enviada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    apagada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Video(Base):
    __tablename__ = "video"
    __table_args__ = (
        one_of("origem", VIDEO_ORIGINS, "origem"),
        sha256_check(),
        CheckConstraint("largura > 0 AND altura > 0", name="dimensoes"),
        CheckConstraint("fps > 0", name="fps"),
        # Material da internet fica sempre bloqueado para treino (ADR 0003).
        CheckConstraint("origem <> 'internet' OR bloqueado_treino", name="internet_bloqueado"),
        # Depois do descarte do vídeo, não sobra referência ao arquivo (ADR 0003).
        CheckConstraint("descartado_em IS NULL OR storage_ref IS NULL", name="descartado_sem_arquivo"),
        # F06-05 (#112; R3, R4 e R9): o arquivo só existe no armazenamento enquanto o vídeo está disponível.
        one_of("situacao", VIDEO_STATES, "situacao"),
        one_of("tipo_midia", VIDEO_MEDIA_TYPES, "tipo_midia"),
        CheckConstraint("tamanho_bytes > 0", name="tamanho"),
        CheckConstraint("(situacao = 'disponivel') = (storage_ref IS NOT NULL)", name="arquivo_disponivel"),
        CheckConstraint("situacao <> 'disponivel' OR enviado_em IS NOT NULL", name="enviado"),
        CheckConstraint("(situacao = 'descartado') = (descartado_em IS NOT NULL)", name="descarte"),
        # Sessão com vários vídeos (F08-03, #211; II4): o ajuste de sincronia fica em até 10 minutos para cada lado.
        CheckConstraint(
            f"deslocamento_ms BETWEEN -{VIDEO_OFFSET_MAX_MS} AND {VIDEO_OFFSET_MAX_MS}", name="deslocamento"
        ),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    dojo_id: Mapped[uuid.UUID] = _dojo_fk()
    sessao_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.sessao_analise.id"), index=True)
    # SHA-256 do arquivo, declarado pelo navegador e conferido na conclusão do envio (R3).
    sha256: Mapped[str] = mapped_column(Text, nullable=False)
    tamanho_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    tipo_midia: Mapped[str] = mapped_column(Text, nullable=False)
    situacao: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'pendente'"))
    # Largura, altura e fps são declarados pelo navegador; o servidor não os confere (R4).
    largura: Mapped[int] = mapped_column(Integer, nullable=False)
    altura: Mapped[int] = mapped_column(Integer, nullable=False)
    # fps real medido (ADR 0001).
    fps: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    origem: Mapped[str] = mapped_column(Text, nullable=False)
    licenca: Mapped[str] = mapped_column(Text, nullable=False)
    bloqueado_treino: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    consentimento_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.consentimento.id"))
    # Versão da declaração de que terceiros filmados autorizaram o uso no serviço (F06-07c1, #118; T6). Nula nos vídeos
    # de antes da F06-07c1.
    versao_declaracao_terceiros: Mapped[str | None] = mapped_column(Text)
    storage_ref: Mapped[str | None] = mapped_column(Text)
    enviado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    descartado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Deslocamento do vídeo na sessão, em ms, ajustado pela pessoa (F08-03, #211; II4): o instante t do vídeo
    # corresponde a t + deslocamento_ms no relógio comum da sessão.
    deslocamento_ms: Mapped[Decimal] = mapped_column(Numeric, nullable=False, server_default=text("0"))
    # Data e hora da gravação, se o navegador a leu do arquivo; o servidor não a confere (II4).
    gravado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    criado_em: Mapped[datetime] = created_at()


class PerfilRegraVersao(Base):
    __tablename__ = "perfil_regra_versao"
    __table_args__ = (
        UniqueConstraint("nome", "versao"),
        CheckConstraint("versao > 0", name="versao"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    nome: Mapped[str] = mapped_column(Text, nullable=False)
    versao: Mapped[int] = mapped_column(Integer, nullable=False)
    parametros: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    # Perfis versionados com aprovador identificado (ADR 0001).
    aprovador: Mapped[str] = mapped_column(Text, nullable=False)
    aprovado_em: Mapped[date] = mapped_column(Date, nullable=False)
    criado_em: Mapped[datetime] = created_at()


class Analise(Base):
    __tablename__ = "analise"
    __table_args__ = (
        one_of("esquema", ANALYSIS_SCHEMAS, "esquema"),
        CheckConstraint("substitui_id IS NULL OR substitui_id <> id", name="nao_substitui_a_si"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    dojo_id: Mapped[uuid.UUID] = _dojo_fk()
    sessao_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.sessao_analise.id"), nullable=False, index=True
    )
    video_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.video.id"), index=True)
    # Keypoints analisados (F06-06, #114; S8). Nulo só para análises de antes da F06-06.
    pose_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.pose_ref.id"), index=True)
    # Contrato do documento (G7): match-analysis.v1, training-analysis.v1 ou fused-match-analysis.v1 (F08-05a).
    esquema: Mapped[str] = mapped_column(Text, nullable=False)
    modelo_sha256: Mapped[str | None] = mapped_column(Text)
    perfil_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.perfil_regra_versao.id"))
    documento: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    substitui_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.analise.id"))
    criada_em: Mapped[datetime] = created_at()


class PoseRef(Base):
    """Keypoints completos ficam no armazenamento (G5); aqui só a referência.

    Desde a F06-05 (#112; R8), os keypoints chegam antes da análise: pertencem à sessão e, se houver, ao vídeo. Desde
    a F06-06 (#114; S8), é a análise que aponta os keypoints (`analise.pose_id`): uma pose pode ter várias análises.
    """

    __tablename__ = "pose_ref"
    __table_args__ = (
        sha256_check(),
        sha256_check("modelo_sha256"),
        CheckConstraint("quadros >= 0", name="quadros"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    dojo_id: Mapped[uuid.UUID] = _dojo_fk()
    sessao_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.sessao_analise.id"), nullable=False, index=True
    )
    video_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.video.id"), index=True)
    storage_ref: Mapped[str] = mapped_column(Text, nullable=False)
    # SHA-256 do NDJSON sem compressão: não muda com o nível do gzip.
    sha256: Mapped[str] = mapped_column(Text, nullable=False)
    quadros: Mapped[int] = mapped_column(Integer, nullable=False)
    # Pesos do modelo que gerou os quadros, todos iguais (R7).
    modelo_sha256: Mapped[str] = mapped_column(Text, nullable=False)
    criado_em: Mapped[datetime] = created_at()


class Transmissao(Base):
    """Keypoints de uma câmera transmitidos ao vivo (F08-06a, #223; decisões L3 a L8).

    - **Quadros:** chegam em lotes pelo WebSocket, validados como no envio do arquivo, e ficam no armazenamento em
      pedaços numerados (`lotes` é o número de pedaços gravados). No fim, viram uma `pose_ref` pelo mesmo caminho do
      envio do arquivo, e os pedaços são apagados.
    - **Retomada:** `ultimo_quadro` e `estado` (o primeiro quadro e o anterior, sem keypoints) deixam a validação
      continuar depois de uma reconexão ou de a API reiniciar.
    - **Relógio** (L5): `inicio_em` é o instante, no relógio do servidor, do `timestamp_ms` zero da câmera.
    - **Métricas** (L7): quadros recebidos, descartados pelo buffer do navegador, pulados pelo motor, conexões e o
      histograma da latência entre a captura e a chegada, em faixas de 10 ms. Nenhuma imagem.
    """

    __tablename__ = "transmissao"
    __table_args__ = (
        one_of("situacao", TRANSMISSION_STATES, "situacao"),
        CheckConstraint(
            "quadros >= 0 AND lotes >= 0 AND bytes >= 0 AND descartados >= 0 AND pulados >= 0 AND conexoes >= 0",
            name="contadores",
        ),
        CheckConstraint("(situacao = 'concluida') = (pose_id IS NOT NULL)", name="pose"),
        CheckConstraint("(situacao = 'falhou') = (erro IS NOT NULL)", name="erro"),
        CheckConstraint("(situacao = 'aberta') = (encerrada_em IS NULL)", name="encerramento"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    dojo_id: Mapped[uuid.UUID] = _dojo_fk()
    sessao_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.sessao_analise.id"), nullable=False, index=True
    )
    criada_por: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.usuario.id"), nullable=False, index=True
    )
    situacao: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'aberta'"))
    # Vídeo gravado junto (L6), dito no fim; sem ele, a pose não tem vídeo e fica fora da fusão.
    video_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.video.id"), index=True)
    pose_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.pose_ref.id"), index=True)
    quadros: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    lotes: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    ultimo_quadro: Mapped[int | None] = mapped_column(BigInteger)
    estado: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    inicio_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    descartados: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    pulados: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    conexoes: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    latencias: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    # Código estável da falha (`midia.erros`), nunca o conteúdo enviado.
    erro: Mapped[str | None] = mapped_column(Text)
    criada_em: Mapped[datetime] = created_at()
    atualizada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    encerrada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FeaturesRef(Base):
    """Envelope de features (`feature-envelope.v1`) no armazenamento (G7). Sem gravação até a F06 (ADR 0001)."""

    __tablename__ = "features_ref"
    __table_args__ = (
        one_of("envelope", FEATURE_ENVELOPES, "envelope"),
        sha256_check(),
        UniqueConstraint("video_id", "key_digest"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    dojo_id: Mapped[uuid.UUID] = _dojo_fk()
    video_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.video.id"), nullable=False)
    envelope: Mapped[str] = mapped_column(Text, nullable=False)
    key_digest: Mapped[str] = mapped_column(Text, nullable=False)
    storage_ref: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(Text, nullable=False)
    criado_em: Mapped[datetime] = created_at()


class Evento(Base):
    __tablename__ = "evento"
    __table_args__ = (
        CheckConstraint("quadro IS NULL OR quadro >= 0", name="quadro"),
        CheckConstraint("instante_ms IS NULL OR instante_ms >= 0", name="instante"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    dojo_id: Mapped[uuid.UUID] = _dojo_fk()
    analise_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.analise.id"), nullable=False, index=True
    )
    tipo: Mapped[str] = mapped_column(Text, nullable=False)
    quadro: Mapped[int | None] = mapped_column(Integer)
    instante_ms: Mapped[Decimal | None] = mapped_column(Numeric)
    dados: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))


class Avaliacao(Base):
    """Avaliação do sistema. Não aceita `UPDATE`: a revisão humana é uma linha de `revisao` (PR-04)."""

    __tablename__ = "avaliacao"
    __table_args__ = (
        one_of("esquema", EVALUATION_SCHEMAS, "esquema"),
        one_of("veredito", VERDICTS, "veredito"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    dojo_id: Mapped[uuid.UUID] = _dojo_fk()
    evento_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.evento.id"), nullable=False, index=True
    )
    perfil_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.perfil_regra_versao.id"), nullable=False
    )
    esquema: Mapped[str] = mapped_column(Text, nullable=False)
    veredito: Mapped[str] = mapped_column(Text, nullable=False)
    pilares: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    criada_em: Mapped[datetime] = created_at()


class Revisao(Base):
    """Revisão humana de uma avaliação (F06-07a, #116; T3). Não aceita `UPDATE`: corrigir é revisar de novo.

    - `discorda` exige o `veredito` do revisor; `confirma` e `falso_positivo`, não.
    - `graduacao_revisor` é a graduação no momento da revisão (ADR 0003), não a de hoje.
    - A revisão não alimenta treino; vários juízes e o modo shinpan ficam para a PR-08.
    """

    __tablename__ = "revisao"
    __table_args__ = (
        one_of("decisao", REVIEW_DECISIONS, "decisao"),
        one_of("veredito", VERDICTS, "veredito"),
        CheckConstraint("(decisao = 'discorda') = (veredito IS NOT NULL)", name="veredito_discorda"),
        CheckConstraint(f"notas IS NULL OR length(notas) BETWEEN 1 AND {REVIEW_NOTES_MAX}", name="notas"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    dojo_id: Mapped[uuid.UUID] = _dojo_fk()
    avaliacao_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.avaliacao.id"), nullable=False, index=True
    )
    revisor_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.usuario.id"), nullable=False)
    decisao: Mapped[str] = mapped_column(Text, nullable=False)
    veredito: Mapped[str | None] = mapped_column(Text)
    graduacao_revisor: Mapped[str | None] = mapped_column(Text)
    notas: Mapped[str | None] = mapped_column(Text)
    criada_em: Mapped[datetime] = created_at()


class Compartilhamento(Base):
    """Leitura concedida pelo kendoca a uma pessoa do dojo (F06-07a, #116; T1 e T2).

    - **Quem:** o titular é kendoca no dojo; o destinatário, professor ou gestor ativo no mesmo dojo. Não há
      "todos os professores".
    - **Escopo:** sessões, análises, eventos e histórico; a URL do vídeo só com `videos`.
    - **Vigência:** até `revogado_em`. O acesso também acaba quando o vínculo de um dos dois termina: a API confere
      a cada requisição. Mudar o escopo revoga e concede de novo, para o histórico ficar completo.
    """

    __tablename__ = "compartilhamento"
    __table_args__ = (
        CheckConstraint("titular_id <> destinatario_id", name="destinatario"),
        CheckConstraint("revogado_em IS NULL OR revogado_em >= concedido_em", name="periodo"),
        Index(
            "uq_compartilhamento_vigente",
            "titular_id",
            "destinatario_id",
            "dojo_id",
            unique=True,
            postgresql_where=text("revogado_em IS NULL"),
        ),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    dojo_id: Mapped[uuid.UUID] = _dojo_fk()
    titular_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.usuario.id"), nullable=False, index=True
    )
    destinatario_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.usuario.id"), nullable=False, index=True
    )
    videos: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    concedido_em: Mapped[datetime] = created_at()
    revogado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


def _usuario_fk(*, index: bool = False) -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.usuario.id"), nullable=False, index=index)


def _titulo() -> CheckConstraint:
    return CheckConstraint(f"length(titulo) BETWEEN 1 AND {TITLE_MAX}", name="titulo")


def _descricao() -> CheckConstraint:
    return CheckConstraint(f"descricao IS NULL OR length(descricao) BETWEEN 1 AND {TEXT_MAX}", name="descricao")


class Atividade(Base):
    """Atividade do dojo (F06-07b, #117; T5): criada por professor ou gestor, vista pelos membros ativos.

    Cancelar preenche `cancelada_em`; a atividade não é apagada.
    """

    __tablename__ = "atividade"
    __table_args__ = (
        _titulo(),
        _descricao(),
        CheckConstraint("cancelada_em IS NULL OR cancelada_em >= criada_em", name="periodo"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    dojo_id: Mapped[uuid.UUID] = _dojo_fk()
    criada_por: Mapped[uuid.UUID] = _usuario_fk()
    titulo: Mapped[str] = mapped_column(Text, nullable=False)
    descricao: Mapped[str | None] = mapped_column(Text)
    # Dia da atividade, quando houver.
    data: Mapped[date | None] = mapped_column(Date)
    criada_em: Mapped[datetime] = created_at()
    cancelada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Meta(Base):
    """Meta de um aluno, criada pelo professor com quem ele compartilhou (F06-07b, #117; T5).

    Sem nota nem escala: título, descrição, prazo e situação. Só a situação muda, de `aberta` para `concluida` ou
    `cancelada`, com `encerrada_em`. As metas automáticas do diagnóstico do legado continuam à parte.
    """

    __tablename__ = "meta"
    __table_args__ = (
        one_of("situacao", GOAL_STATES, "situacao"),
        _titulo(),
        _descricao(),
        CheckConstraint("kendoca_id <> professor_id", name="autor"),
        CheckConstraint("(situacao = 'aberta') = (encerrada_em IS NULL)", name="encerramento"),
        CheckConstraint("encerrada_em IS NULL OR encerrada_em >= criada_em", name="periodo"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    dojo_id: Mapped[uuid.UUID] = _dojo_fk()
    kendoca_id: Mapped[uuid.UUID] = _usuario_fk(index=True)
    professor_id: Mapped[uuid.UUID] = _usuario_fk()
    titulo: Mapped[str] = mapped_column(Text, nullable=False)
    descricao: Mapped[str | None] = mapped_column(Text)
    prazo: Mapped[date | None] = mapped_column(Date)
    situacao: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'aberta'"))
    criada_em: Mapped[datetime] = created_at()
    encerrada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Parecer(Base):
    """Avaliação ou feedback do professor para um aluno, em texto (F06-07b, #117; T5).

    Não aceita `UPDATE`: corrigir é escrever outro parecer. Pode apontar uma sessão ou uma análise do aluno, nunca as
    duas. Sem nota nem escala.
    """

    __tablename__ = "parecer"
    __table_args__ = (
        one_of("tipo", OPINION_KINDS, "tipo"),
        CheckConstraint(f"length(texto) BETWEEN 1 AND {TEXT_MAX}", name="texto"),
        CheckConstraint("kendoca_id <> autor_id", name="autor"),
        CheckConstraint("num_nonnulls(sessao_id, analise_id) <= 1", name="ligacao"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    dojo_id: Mapped[uuid.UUID] = _dojo_fk()
    kendoca_id: Mapped[uuid.UUID] = _usuario_fk(index=True)
    autor_id: Mapped[uuid.UUID] = _usuario_fk()
    tipo: Mapped[str] = mapped_column(Text, nullable=False)
    texto: Mapped[str] = mapped_column(Text, nullable=False)
    sessao_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.sessao_analise.id"))
    analise_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.analise.id"))
    criada_em: Mapped[datetime] = created_at()


class Tarefa(Base):
    """Trabalho finito da fila (F06-06, #114; decisões N4 e S1 a S5).

    - **Reserva:** o trabalhador pega a próxima tarefa pela função `app.reservar_tarefa`, com `SKIP LOCKED`; a reserva
      vale até `reservada_ate` e é renovada a cada lote. Reserva vencida devolve a tarefa à fila.
    - **Idempotência** (S4): `chave_idempotencia` é única por solicitante; `pedido_sha256` guarda o resumo do pedido,
      para recusar a mesma chave com outro corpo.
    - **Parâmetros:** só IDs e escolhas do pedido (perfil, modalidade, trechos); nunca keypoints nem notas.
    """

    __tablename__ = "tarefa"
    __table_args__ = (
        one_of("tipo", TASK_KINDS, "tipo"),
        one_of("situacao", TASK_STATES, "situacao"),
        sha256_check("pedido_sha256"),
        UniqueConstraint("solicitante_id", "chave_idempotencia"),
        CheckConstraint("length(chave_idempotencia) BETWEEN 1 AND 200", name="chave"),
        CheckConstraint("max_tentativas > 0 AND tentativas BETWEEN 0 AND max_tentativas", name="tentativas"),
        CheckConstraint("progresso >= 0 AND (total IS NULL OR progresso <= total)", name="progresso"),
        CheckConstraint("(situacao = 'executando') = (reservada_ate IS NOT NULL)", name="reserva"),
        CheckConstraint(
            "(tipo = 'analise' AND (situacao = 'concluida') = (analise_id IS NOT NULL)) "
            "OR (tipo <> 'analise' AND analise_id IS NULL)",
            name="resultado",
        ),
        # A análise é de um dojo; exportação e exclusão são da conta de um titular (F06-07c2, #118).
        CheckConstraint("(tipo = 'analise') = (dojo_id IS NOT NULL)", name="dojo"),
        CheckConstraint("(tipo = 'analise') = (titular_id IS NULL)", name="titular"),
        CheckConstraint("(situacao = 'falhou') = (erro IS NOT NULL)", name="erro"),
        # Resultado da IA (ADR 0013): só nas tarefas de IA concluídas; a limpeza o apaga 24 h depois.
        CheckConstraint(
            "resultado IS NULL OR (tipo IN ('ia-ficha', 'ia-leitura') AND situacao = 'concluida')", name="resultado_ia"
        ),
        CheckConstraint(
            "(situacao IN ('concluida', 'falhou', 'cancelada')) = (concluida_em IS NOT NULL)", name="encerramento"
        ),
        Index("ix_tarefa_fila", "disponivel_em", postgresql_where=text("situacao = 'pendente'")),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    # Nulo só na exportação e na exclusão, que são da conta (F06-07c2, #118).
    dojo_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.dojo.id"), index=True)
    solicitante_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.usuario.id"), nullable=False, index=True
    )
    # Dono dos dados da exportação ou da exclusão: o próprio solicitante, ou o menor, quando o responsável pede.
    titular_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.usuario.id"), index=True)
    tipo: Mapped[str] = mapped_column(Text, nullable=False)
    situacao: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'pendente'"))
    chave_idempotencia: Mapped[str] = mapped_column(Text, nullable=False)
    pedido_sha256: Mapped[str] = mapped_column(Text, nullable=False)
    parametros: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    tentativas: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    max_tentativas: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("3"))
    disponivel_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    reservada_ate: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Quadros processados e total de quadros (S6).
    progresso: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    total: Mapped[int | None] = mapped_column(Integer)
    cancelamento_pedido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    iniciada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    concluida_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Código estável da falha (`analises.erros`), nunca uma mensagem com dados.
    erro: Mapped[str | None] = mapped_column(Text)
    analise_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.analise.id"))
    # Resposta validada da IA nas tarefas `ia-*` (ADR 0013); nula nas outras e depois da limpeza.
    resultado: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    criada_em: Mapped[datetime] = created_at()


class Auditoria(Base):
    """Trilha de auditoria, sem conteúdo privado (PR-04). Não aceita `UPDATE`, `DELETE` nem `TRUNCATE`."""

    __tablename__ = "auditoria"
    __table_args__ = (Index("ix_auditoria_em", "em", "id"), _APP)

    id: Mapped[uuid.UUID] = uuid_pk()
    # Nulo nas operações administrativas fora de um dojo.
    dojo_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.dojo.id"), index=True)
    # Nulo nas operações do sistema, como a importação do legado.
    ator_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.usuario.id"))
    acao: Mapped[str] = mapped_column(Text, nullable=False)
    alvo_tipo: Mapped[str | None] = mapped_column(Text)
    alvo_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    em: Mapped[datetime] = created_at()
