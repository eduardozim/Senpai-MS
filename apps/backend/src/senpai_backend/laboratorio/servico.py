"""Casos de uso do registro de fontes, licenças e vídeos do laboratório (F09-02, #278; decisões LC1 a LC7).

- **Quem** (LC2): só o administrador da plataforma. Qualquer outra conta recebe `sem-permissao`, com `acesso.negado` na
  auditoria; o RLS das três tabelas repete a regra no banco.
- **Fonte:** um canal do YouTube ou gravações próprias. O vídeo de canal exige o ID do YouTube: sem ele, não daria
  para saber se é um dos vídeos bloqueados do legado (LC6).
- **Licença** (LC3): não se edita. Para corrigir ou renovar, registra-se outra e aplica-se aos vídeos da fonte. O
  contrato não entra no sistema: só a referência de onde ele está.
- **Retirada** (LC5): sem volta, de propósito. O vídeo retirado não pode ser registrado de novo (o hash é único).
- **Manifesto** (LC7, ADR 0003): sem nome nem endereço do canal, sem ID do YouTube e sem a referência da licença.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from sqlalchemy import Row, Select, func, select, tuple_, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from senpai_backend import auditoria
from senpai_backend.identidade.servico import Autenticacao
from senpai_backend.laboratorio import regras
from senpai_backend.laboratorio.erros import ErroLaboratorio
from senpai_backend.models.identidade import AdministradorPlataforma
from senpai_backend.models.laboratorio import LabFonte, LabLicenca, LabVideo

VERSAO_MANIFESTO = "manifesto-laboratorio.v1"
# ADR 0003, decisão 3 e adendo de 2026-12-26.
DESCARTE = {"treino": "depois da revisão dos golpes", "referencia": "depois da homologação (F11)"}


@dataclass(frozen=True)
class NovaLicenca:
    permite_treino: bool
    permite_comercial: bool
    vale_de: date
    vale_ate: date | None
    sem_menores: bool
    filmados_autorizaram: bool
    referencia: str


@dataclass(frozen=True)
class NovoVideo:
    fonte_id: uuid.UUID
    licenca_id: uuid.UUID | None
    sha256: str
    tamanho_bytes: int
    youtube_id: str | None
    finalidade: str


@dataclass(frozen=True)
class VideoSituacao:
    video: LabVideo
    motivos: list[regras.Motivo]


@dataclass(frozen=True)
class ItemManifesto:
    codigo: uuid.UUID
    sha256: str
    origem: str
    licenca: uuid.UUID | None
    finalidade: str
    pode_treinar: bool
    motivos: list[regras.Motivo]
    descarte: str


@dataclass(frozen=True)
class Manifesto:
    versao: str
    gerado_em: datetime
    videos: list[ItemManifesto]


def _consulta() -> Select[LabVideo, LabLicenca, str, Any]:
    """Vídeo, licença (nula se não houver), tipo da fonte e se está entre os bloqueados do legado."""
    return (
        select(
            LabVideo,
            LabLicenca,
            LabFonte.tipo,
            func.coalesce(func.app.video_no_legado(LabVideo.youtube_id), False),
        )
        .join(LabFonte, LabFonte.id == LabVideo.fonte_id)
        .outerjoin(LabLicenca, LabLicenca.id == LabVideo.licenca_id)
    )


class Laboratorio:
    def __init__(self, db: Session, auth: Autenticacao, agora: Callable[[], datetime]) -> None:
        self._db = db
        self._eu = auth.usuario.id
        self._agora = agora

    def _exigir(self, alvo_tipo: str, alvo_id: uuid.UUID | None = None) -> None:
        if self._db.get(AdministradorPlataforma, self._eu) is None:
            auditoria.registrar(self._db, "acesso.negado", ator_id=self._eu, alvo_tipo=alvo_tipo, alvo_id=alvo_id)
            self._db.commit()
            raise ErroLaboratorio("sem-permissao")

    def _auditar(self, acao: str, alvo_tipo: str, alvo_id: uuid.UUID) -> None:
        auditoria.registrar(self._db, f"laboratorio.{acao}", ator_id=self._eu, alvo_tipo=alvo_tipo, alvo_id=alvo_id)

    # --- Fontes ----------------------------------------------------------------------------------------------------

    def fontes(self) -> list[LabFonte]:
        self._exigir("lab_fonte")
        return list(self._db.scalars(select(LabFonte).order_by(LabFonte.criada_em, LabFonte.id)))

    def criar_fonte(self, tipo: str, nome: str, endereco: str | None) -> LabFonte:
        self._exigir("lab_fonte")
        fonte = LabFonte(tipo=tipo, nome=nome, endereco=endereco, criada_por=self._eu, criada_em=self._agora())
        self._db.add(fonte)
        self._db.flush()
        self._auditar("fonte_criada", "lab_fonte", fonte.id)
        return fonte

    def _fonte(self, fonte_id: uuid.UUID) -> LabFonte:
        fonte = self._db.get(LabFonte, fonte_id)
        if fonte is None:
            raise ErroLaboratorio("nao-encontrado")
        return fonte

    # --- Licenças --------------------------------------------------------------------------------------------------

    def licencas(self, fonte_id: uuid.UUID) -> list[LabLicenca]:
        self._exigir("lab_fonte", fonte_id)
        self._fonte(fonte_id)
        consulta = select(LabLicenca).where(LabLicenca.fonte_id == fonte_id)
        return list(self._db.scalars(consulta.order_by(LabLicenca.criada_em, LabLicenca.id)))

    def criar_licenca(self, fonte_id: uuid.UUID, dados: NovaLicenca) -> LabLicenca:
        self._exigir("lab_fonte", fonte_id)
        self._fonte(fonte_id)
        licenca = LabLicenca(fonte_id=fonte_id, criada_por=self._eu, criada_em=self._agora(), **vars(dados))
        self._db.add(licenca)
        self._db.flush()
        self._auditar("licenca_criada", "lab_licenca", licenca.id)
        return licenca

    def _licenca(self, licenca_id: uuid.UUID) -> LabLicenca:
        """A licença, travada até o fim da transação: retirar e usar ao mesmo tempo não se cruzam."""
        licenca = self._db.get(LabLicenca, licenca_id, with_for_update=True)
        if licenca is None:
            raise ErroLaboratorio("nao-encontrado")
        if licenca.retirada_em is not None:
            raise ErroLaboratorio("licenca-retirada")
        return licenca

    def aplicar_licenca(self, licenca_id: uuid.UUID) -> int:
        """Liga a licença a todos os vídeos da fonte que não foram retirados. Devolve quantos mudaram."""
        self._exigir("lab_licenca", licenca_id)
        licenca = self._licenca(licenca_id)
        mudados = self._db.scalars(
            update(LabVideo)
            .where(
                LabVideo.fonte_id == licenca.fonte_id,
                LabVideo.retirado_em.is_(None),
                LabVideo.licenca_id.is_distinct_from(licenca.id),
            )
            .values(licenca_id=licenca.id)
            .returning(LabVideo.id)
        ).all()
        self._auditar("licenca_aplicada", "lab_licenca", licenca.id)
        return len(mudados)

    def retirar_licenca(self, licenca_id: uuid.UUID) -> LabLicenca:
        self._exigir("lab_licenca", licenca_id)
        licenca = self._licenca(licenca_id)
        licenca.retirada_em = self._agora()
        licenca.retirada_por = self._eu
        self._auditar("licenca_retirada", "lab_licenca", licenca.id)
        return licenca

    # --- Vídeos ----------------------------------------------------------------------------------------------------

    def _situacao(self, linha: Row[LabVideo, LabLicenca, str, Any]) -> VideoSituacao:
        video, licenca, _, no_legado = linha
        return VideoSituacao(video, regras.motivos(video, licenca, no_legado, regras.dia(self._agora())))

    def _ler(self, video_id: uuid.UUID) -> VideoSituacao:
        self._db.flush()
        return self._situacao(self._db.execute(_consulta().where(LabVideo.id == video_id)).one())

    def videos(
        self, fonte_id: uuid.UUID | None, antes: datetime | None, antes_id: uuid.UUID | None, limite: int
    ) -> list[VideoSituacao]:
        """Do mais novo para o mais antigo; `antes` e `antes_id` são os do último item da página anterior."""
        self._exigir("lab_video")
        consulta = _consulta()
        if fonte_id is not None:
            consulta = consulta.where(LabVideo.fonte_id == fonte_id)
        if antes is not None and antes_id is not None:
            consulta = consulta.where(tuple_(LabVideo.criado_em, LabVideo.id) < tuple_(antes, antes_id))
        consulta = consulta.order_by(LabVideo.criado_em.desc(), LabVideo.id.desc()).limit(limite)
        return [self._situacao(linha) for linha in self._db.execute(consulta)]

    def registrar_video(self, dados: NovoVideo) -> VideoSituacao:
        self._exigir("lab_video")
        fonte = self._fonte(dados.fonte_id)
        if (fonte.tipo == "youtube") != (dados.youtube_id is not None):
            raise ErroLaboratorio("id-youtube-incompativel")
        if dados.licenca_id is not None and self._licenca(dados.licenca_id).fonte_id != fonte.id:
            raise ErroLaboratorio("licenca-outra-fonte")
        video = LabVideo(criado_por=self._eu, criado_em=self._agora(), **vars(dados))
        try:
            with self._db.begin_nested():
                self._db.add(video)
        except IntegrityError:
            # Fonte e licença já foram conferidas: sobram o hash e o ID do YouTube, que são únicos.
            raise ErroLaboratorio("video-repetido") from None
        self._auditar("video_registrado", "lab_video", video.id)
        return self._ler(video.id)

    def _video(self, video_id: uuid.UUID) -> LabVideo:
        video = self._db.get(LabVideo, video_id, with_for_update=True)
        if video is None:
            raise ErroLaboratorio("nao-encontrado")
        if video.retirado_em is not None:
            raise ErroLaboratorio("video-retirado")
        return video

    def retirar_video(self, video_id: uuid.UUID) -> VideoSituacao:
        self._exigir("lab_video", video_id)
        video = self._video(video_id)
        video.retirado_em = self._agora()
        video.retirado_por = self._eu
        self._auditar("video_retirado", "lab_video", video.id)
        return self._ler(video.id)

    def liberar_video(self, video_id: uuid.UUID) -> VideoSituacao:
        """Confirma, item a item, que um vídeo bloqueado do legado agora tem licença (LC6; ADR 0003, decisão 1)."""
        self._exigir("lab_video", video_id)
        video = self._video(video_id)
        if "bloqueado-no-legado" not in self._ler(video.id).motivos:
            raise ErroLaboratorio("video-sem-bloqueio")
        video.liberado_em = self._agora()
        video.liberado_por = self._eu
        self._auditar("video_liberado", "lab_video", video.id)
        return self._ler(video.id)

    # --- Manifesto -------------------------------------------------------------------------------------------------

    def manifesto(self) -> Manifesto:
        self._exigir("lab_video")
        itens = []
        for linha in self._db.execute(_consulta().order_by(LabVideo.criado_em, LabVideo.id)):
            video, motivos = linha[0], self._situacao(linha).motivos
            itens.append(
                ItemManifesto(
                    codigo=video.id,
                    sha256=video.sha256,
                    origem=linha[2],
                    licenca=video.licenca_id,
                    finalidade=video.finalidade,
                    pode_treinar=not motivos,
                    motivos=motivos,
                    descarte=DESCARTE[video.finalidade],
                )
            )
        return Manifesto(VERSAO_MANIFESTO, self._agora(), itens)
