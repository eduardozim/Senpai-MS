"""Busca de vídeos para o laboratório, schema `app` (F09 entrega 2, #299; decisões LH, LI e LJ).

- **Fora dos dojos**, como o resto do laboratório: o RLS só mostra as linhas ao administrador da plataforma. O coletor,
  o programa que busca e baixa no computador do responsável, age em nome de quem criou a chave dele.
- **`lab_canal`:** canal encontrado ou colado. Autorizar cria a fonte e a licença; sem elas, nada dele é baixado.
- **`lab_candidato`:** vídeo encontrado, sem o arquivo. De canal não autorizado, só alguns exemplos (LI9).
- **`lab_busca`:** um pedido de busca, um por vez.
- **`lab_coletor`:** a chave do coletor, só o SHA-256. No máximo uma vale por vez.
- **`lab_conta`:** os cookies da conta de download, cifrados (LJ2). Uma linha só, que some ao apagar.
- **`lab_ajuste`:** consultas e limites. Uma linha só; sem ela, valem os padrões.
- **`lab_regulamento`:** o hash de cada regulamento oficial, para avisar quando mudar (LI10).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    SmallInteger,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from senpai_backend.models.base import SCHEMA_APP, Base, created_at, one_of, sha256_check, uuid_pk
from senpai_backend.models.laboratorio import SOURCE_NAME_MAX, YOUTUBE_ID_PATTERN

CHANNEL_ID_PATTERN = "^UC[A-Za-z0-9_-]{22}$"
CHANNEL_HANDLE_MAX = 100
CHANNEL_STATES = ("aguardando", "autorizado", "rejeitado")
CANDIDATE_TITLE_MAX = 300
CANDIDATE_STATES = ("novo", "baixado", "falhou")
# Por que aquele vídeo não foi baixado; a recusa do YouTube encerra a busca e não marca o vídeo.
CANDIDATE_FAILURES = ("longo", "indisponivel", "sem-formato", "outro")
SEARCH_STATES = ("pedida", "andando", "concluida", "interrompida", "cancelada")
SEARCH_OPEN = ("pedida", "andando")
SEARCH_WARNINGS = ("youtube-recusou", "sem-espaco", "limite-da-pasta", "sem-conexao", "outro")
ACCOUNT_STATES = ("nao-testada", "funcionando", "recusada")
REGULATIONS = ("fik-regras-2021", "fik-revisao-2023", "fik-manual-2025")

_APP = {"schema": SCHEMA_APP}


def _usuario() -> ForeignKey:
    return ForeignKey(f"{SCHEMA_APP}.usuario.id")


def _momento() -> Mapped[datetime | None]:
    return mapped_column(DateTime(timezone=True))


def _linha_unica() -> Mapped[int]:
    """Chave de uma tabela com uma linha só."""
    return mapped_column(SmallInteger, primary_key=True, autoincrement=False)


class LabCanal(Base):
    __tablename__ = "lab_canal"
    __table_args__ = (
        UniqueConstraint("youtube_id"),
        UniqueConstraint("apelido"),
        UniqueConstraint("fonte_id"),
        CheckConstraint(f"youtube_id ~ '{CHANNEL_ID_PATTERN}'", name="youtube_id"),
        CheckConstraint(f"length(apelido) BETWEEN 2 AND {CHANNEL_HANDLE_MAX}", name="apelido"),
        CheckConstraint("youtube_id IS NOT NULL OR apelido IS NOT NULL", name="identificacao"),
        CheckConstraint(f"length(nome) BETWEEN 1 AND {SOURCE_NAME_MAX}", name="nome"),
        one_of("situacao", CHANNEL_STATES, "situacao"),
        CheckConstraint("situacao <> 'autorizado' OR fonte_id IS NOT NULL", name="autorizacao"),
        CheckConstraint("(situacao = 'aguardando') = (decidido_em IS NULL)", name="decisao"),
        CheckConstraint("(decidido_em IS NULL) = (decidido_por IS NULL)", name="decisor"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    # Nulo só no canal colado pelo apelido, até o coletor descobrir o ID.
    youtube_id: Mapped[str | None] = mapped_column(Text)
    apelido: Mapped[str | None] = mapped_column(Text)
    nome: Mapped[str] = mapped_column(Text, nullable=False)
    situacao: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'aguardando'"))
    # A fonte criada na primeira autorização; continua ligada se o canal for rejeitado depois.
    fonte_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey(f"{SCHEMA_APP}.lab_fonte.id"))
    encontrado_em: Mapped[datetime] = created_at()
    decidido_em: Mapped[datetime | None] = _momento()
    decidido_por: Mapped[uuid.UUID | None] = mapped_column(Uuid, _usuario())


class LabBusca(Base):
    __tablename__ = "lab_busca"
    __table_args__ = (
        one_of("situacao", SEARCH_STATES, "situacao"),
        one_of("aviso", SEARCH_WARNINGS, "aviso"),
        CheckConstraint("(situacao IN ('pedida', 'andando')) = (encerrada_em IS NULL)", name="encerramento"),
        CheckConstraint("canais_novos >= 0 AND videos_novos >= 0 AND baixados >= 0", name="contagens"),
        # Uma aberta por vez.
        Index(
            "uq_lab_busca_aberta",
            text("(true)"),
            unique=True,
            postgresql_where=text("situacao IN ('pedida', 'andando')"),
        ),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    situacao: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'pedida'"))
    aviso: Mapped[str | None] = mapped_column(Text)
    canais_novos: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    videos_novos: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    baixados: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    pedida_por: Mapped[uuid.UUID] = mapped_column(Uuid, _usuario(), nullable=False)
    pedida_em: Mapped[datetime] = created_at()
    iniciada_em: Mapped[datetime | None] = _momento()
    encerrada_em: Mapped[datetime | None] = _momento()


class LabCandidato(Base):
    __tablename__ = "lab_candidato"
    __table_args__ = (
        UniqueConstraint("youtube_id"),
        CheckConstraint(f"youtube_id ~ '{YOUTUBE_ID_PATTERN}'", name="youtube_id"),
        CheckConstraint(f"length(titulo) BETWEEN 1 AND {CANDIDATE_TITLE_MAX}", name="titulo"),
        CheckConstraint("duracao_s > 0", name="duracao"),
        one_of("situacao", CANDIDATE_STATES, "situacao"),
        one_of("falha", CANDIDATE_FAILURES, "falha"),
        CheckConstraint("(situacao = 'falhou') = (falha IS NOT NULL)", name="falha_situacao"),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    canal_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey(f"{SCHEMA_APP}.lab_canal.id"), nullable=False, index=True
    )
    youtube_id: Mapped[str] = mapped_column(Text, nullable=False)
    titulo: Mapped[str] = mapped_column(Text, nullable=False)
    duracao_s: Mapped[int | None] = mapped_column(Integer)
    situacao: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'novo'"))
    falha: Mapped[str | None] = mapped_column(Text)
    encontrado_em: Mapped[datetime] = created_at()


class LabColetor(Base):
    __tablename__ = "lab_coletor"
    __table_args__ = (
        UniqueConstraint("chave_sha256"),
        sha256_check("chave_sha256"),
        Index("uq_lab_coletor_ativo", text("(true)"), unique=True, postgresql_where=text("cancelada_em IS NULL")),
        _APP,
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    chave_sha256: Mapped[str] = mapped_column(Text, nullable=False)
    criada_por: Mapped[uuid.UUID] = mapped_column(Uuid, _usuario(), nullable=False)
    criada_em: Mapped[datetime] = created_at()
    usada_em: Mapped[datetime | None] = _momento()
    cancelada_em: Mapped[datetime | None] = _momento()


class LabConta(Base):
    __tablename__ = "lab_conta"
    __table_args__ = (
        CheckConstraint("id = 1", name="linha_unica"),
        one_of("situacao", ACCOUNT_STATES, "situacao"),
        _APP,
    )

    id: Mapped[int] = _linha_unica()
    cookies: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    situacao: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'nao-testada'"))
    situacao_em: Mapped[datetime | None] = _momento()
    enviada_por: Mapped[uuid.UUID] = mapped_column(Uuid, _usuario(), nullable=False)
    enviada_em: Mapped[datetime] = created_at()


class LabAjuste(Base):
    __tablename__ = "lab_ajuste"
    __table_args__ = (
        CheckConstraint("id = 1", name="linha_unica"),
        CheckConstraint("cardinality(consultas) BETWEEN 1 AND 50", name="consultas"),
        CheckConstraint("resultados BETWEEN 1 AND 50", name="resultados"),
        CheckConstraint("videos_por_rodada BETWEEN 1 AND 50", name="videos_por_rodada"),
        CheckConstraint("duracao_maxima_min BETWEEN 1 AND 240", name="duracao_maxima_min"),
        CheckConstraint("limite_gb BETWEEN 1 AND 2000", name="limite_gb"),
        CheckConstraint("reserva_gb BETWEEN 5 AND 2000", name="reserva_gb"),
        _APP,
    )

    id: Mapped[int] = _linha_unica()
    consultas: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    # Resultados por consulta.
    resultados: Mapped[int] = mapped_column(Integer, nullable=False)
    videos_por_rodada: Mapped[int] = mapped_column(Integer, nullable=False)
    duracao_maxima_min: Mapped[int] = mapped_column(Integer, nullable=False)
    # Quanto os vídeos baixados podem ocupar, e quanto tem de sobrar no disco.
    limite_gb: Mapped[int] = mapped_column(Integer, nullable=False)
    reserva_gb: Mapped[int] = mapped_column(Integer, nullable=False)


class LabRegulamento(Base):
    __tablename__ = "lab_regulamento"
    __table_args__ = (
        one_of("codigo", REGULATIONS, "codigo"),
        sha256_check(),
        CheckConstraint("tamanho_bytes > 0", name="tamanho"),
        _APP,
    )

    codigo: Mapped[str] = mapped_column(Text, primary_key=True)
    sha256: Mapped[str] = mapped_column(Text, nullable=False)
    tamanho_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    conferido_em: Mapped[datetime] = created_at()
    # Quando o arquivo ficou diferente do anterior; nulo enquanto nunca mudou.
    mudou_em: Mapped[datetime | None] = _momento()
