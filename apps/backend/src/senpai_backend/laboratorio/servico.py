"""Casos de uso do registro de fontes, licenças e vídeos do laboratório (F09-02, #278; decisões LC1 a LC7).
A extração das poses (F09-03, #299) fica em `extracoes.py`; aqui estão a busca pelo hash, a marca "não serve" e o que a
retirada do vídeo apaga.

- **Quem** (LC2): só o administrador da plataforma. Qualquer outra conta recebe `sem-permissao`, com `acesso.negado` na
  auditoria; o RLS das três tabelas repete a regra no banco.
- **Fonte:** um canal do YouTube ou gravações próprias. O vídeo de canal exige o ID do YouTube: sem ele, não daria
  para saber se é um dos vídeos bloqueados do legado (LC6). O nome e o endereço se corrigem; apagar, com as licenças,
  só a fonte que nunca teve vídeo, nem retirado (CA1 a CA3).
- **Licença** (LC3): não se edita. Para corrigir ou renovar, registra-se outra e aplica-se aos vídeos da fonte. O
  contrato não entra no sistema: só a referência de onde ele está.
- **Retirada** (LC5): sem volta, de propósito. O vídeo retirado não pode ser registrado de novo (o hash é único).
  Ela apaga as poses do vídeo (LE10): a linha da extração fica, como `apagada`. Retirar a licença só bloqueia.
- **"Não serve"** (LE8): marcado e desfeito pela pessoa. Bloqueia o treino e a extração, e não apaga nada.
- **Manifesto** (LC7, ADR 0003): sem nome nem endereço do canal, sem ID do YouTube e sem a referência da licença.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Protocol

from sqlalchemy import Row, Select, case, delete, func, select, tuple_, update
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from senpai_backend import auditoria
from senpai_backend.armazenamento.local import ArmazenamentoLocal
from senpai_backend.laboratorio import regras
from senpai_backend.laboratorio.erros import ErroLaboratorio
from senpai_backend.midia.erros import ErroMidia
from senpai_backend.models.busca import LabCanal
from senpai_backend.models.dominio import Usuario
from senpai_backend.models.identidade import AdministradorPlataforma
from senpai_backend.models.laboratorio import (
    EXTRACTION_ACTIVE,
    LabExtracao,
    LabFonte,
    LabLicenca,
    LabSugestao,
    LabTrilha,
    LabVideo,
)

VERSAO_MANIFESTO = "manifesto-laboratorio.v1"
# ADR 0003, decisão 3 e adendo de 2026-12-26.
DESCARTE = {"treino": "depois da revisão dos golpes", "referencia": "depois da homologação (F11)"}
# Travas da fonte: quem registra uma licença ou um vídeo nela e quem a apaga esperam um pelo outro.
_EM_USO = {"read": True, "key_share": True}
_PARA_MUDAR = {"key_share": True}
_PARA_APAGAR = {"key_share": False}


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
    # A extração com poses, se houver; senão, a última tentativa.
    extracao: LabExtracao | None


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


def consulta_dos_videos() -> Select[LabVideo, LabLicenca, str, Any]:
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


class Quem(Protocol):
    """A conta que age: a da sessão ou, no coletor, a de quem criou a chave dele."""

    @property
    def usuario(self) -> Usuario: ...


class Laboratorio:
    def __init__(
        self,
        db: Session,
        auth: Quem,
        agora: Callable[[], datetime],
        armazenamento: ArmazenamentoLocal | None = None,
    ) -> None:
        """Sem `armazenamento`, só não dá para retirar um vídeo que tem poses."""
        self._db = db
        self._eu = auth.usuario.id
        self._agora = agora
        self._armazenamento = armazenamento

    def _exigir(self, alvo_tipo: str, alvo_id: uuid.UUID | None = None) -> None:
        if self._db.get(AdministradorPlataforma, self._eu) is None:
            auditoria.registrar(self._db, "acesso.negado", ator_id=self._eu, alvo_tipo=alvo_tipo, alvo_id=alvo_id)
            self._db.commit()
            raise ErroLaboratorio("sem-permissao")

    def _auditar(self, acao: str, alvo_tipo: str, alvo_id: uuid.UUID | None) -> None:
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

    def _fonte(self, fonte_id: uuid.UUID, trava: dict[str, bool] | None = None) -> LabFonte:
        fonte = self._db.get(LabFonte, fonte_id, with_for_update=trava)
        if fonte is None:
            raise ErroLaboratorio("nao-encontrado")
        return fonte

    def corrigir_fonte(self, fonte_id: uuid.UUID, nome: str, endereco: str | None) -> LabFonte:
        """O tipo não muda: dele depende a exigência do ID do YouTube nos vídeos (CA1)."""
        self._exigir("lab_fonte", fonte_id)
        fonte = self._fonte(fonte_id, _PARA_MUDAR)
        if (fonte.nome, fonte.endereco) != (nome, endereco):
            fonte.nome, fonte.endereco = nome, endereco
            self._auditar("fonte_corrigida", "lab_fonte", fonte.id)
        return fonte

    def apagar_fonte(self, fonte_id: uuid.UUID) -> None:
        """Apaga a fonte e as licenças dela. Com vídeo, mesmo retirado, recusa: a licença dele é histórico (CA3)."""
        self._exigir("lab_fonte", fonte_id)
        fonte = self._fonte(fonte_id, _PARA_APAGAR)
        if self._db.scalar(select(LabVideo.id).where(LabVideo.fonte_id == fonte_id).limit(1)) is not None:
            raise ErroLaboratorio("fonte-com-videos")
        # O canal autorizado volta a esperar a decisão, porque a autorização era a licença que sai agora; o rejeitado
        # continua rejeitado, só sem a fonte.
        self._db.execute(
            update(LabCanal)
            .where(LabCanal.fonte_id == fonte_id, LabCanal.situacao == "autorizado")
            .values(fonte_id=None, situacao="aguardando", decidido_em=None, decidido_por=None)
        )
        self._db.execute(update(LabCanal).where(LabCanal.fonte_id == fonte_id).values(fonte_id=None))
        self._db.execute(delete(LabLicenca).where(LabLicenca.fonte_id == fonte_id))
        self._db.delete(fonte)
        self._auditar("fonte_apagada", "lab_fonte", fonte_id)

    # --- Licenças --------------------------------------------------------------------------------------------------

    def licencas(self, fonte_id: uuid.UUID) -> list[LabLicenca]:
        self._exigir("lab_fonte", fonte_id)
        self._fonte(fonte_id)
        consulta = select(LabLicenca).where(LabLicenca.fonte_id == fonte_id)
        return list(self._db.scalars(consulta.order_by(LabLicenca.criada_em, LabLicenca.id)))

    def criar_licenca(self, fonte_id: uuid.UUID, dados: NovaLicenca) -> LabLicenca:
        self._exigir("lab_fonte", fonte_id)
        self._fonte(fonte_id, _EM_USO)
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

    def _motivos(self, linha: Row[LabVideo, LabLicenca, str, Any]) -> list[regras.Motivo]:
        video, licenca, _, no_legado = linha
        return regras.motivos(video, licenca, no_legado, regras.dia(self._agora()))

    def _situacoes(self, linhas: Sequence[Row[LabVideo, LabLicenca, str, Any]]) -> list[VideoSituacao]:
        ativa_antes = case((LabExtracao.situacao.in_(EXTRACTION_ACTIVE), 0), else_=1)
        extracoes = self._db.scalars(
            select(LabExtracao)
            .ext(distinct_on(LabExtracao.video_id))
            .where(LabExtracao.video_id.in_([linha[0].id for linha in linhas]))
            .order_by(LabExtracao.video_id, ativa_antes, LabExtracao.iniciada_em.desc(), LabExtracao.id)
        )
        por_video = {extracao.video_id: extracao for extracao in extracoes}
        return [VideoSituacao(linha[0], self._motivos(linha), por_video.get(linha[0].id)) for linha in linhas]

    def _ler(self, video_id: uuid.UUID) -> VideoSituacao:
        self._db.flush()
        return self._situacoes([self._db.execute(consulta_dos_videos().where(LabVideo.id == video_id)).one()])[0]

    def videos(
        self, fonte_id: uuid.UUID | None, antes: datetime | None, antes_id: uuid.UUID | None, limite: int
    ) -> list[VideoSituacao]:
        """Do mais novo para o mais antigo; `antes` e `antes_id` são os do último item da página anterior."""
        self._exigir("lab_video")
        consulta = consulta_dos_videos()
        if fonte_id is not None:
            consulta = consulta.where(LabVideo.fonte_id == fonte_id)
        if antes is not None and antes_id is not None:
            consulta = consulta.where(tuple_(LabVideo.criado_em, LabVideo.id) < tuple_(antes, antes_id))
        consulta = consulta.order_by(LabVideo.criado_em.desc(), LabVideo.id.desc()).limit(limite)
        return self._situacoes(self._db.execute(consulta).all())

    def procurar_videos(self, hashes: list[str]) -> list[VideoSituacao]:
        """Os vídeos já registrados com esses SHA-256, para reconhecer os arquivos de uma pasta (LE1)."""
        self._exigir("lab_video")
        consulta = consulta_dos_videos().where(LabVideo.sha256.in_(hashes)).order_by(LabVideo.criado_em, LabVideo.id)
        return self._situacoes(self._db.execute(consulta).all())

    def registrar_video(self, dados: NovoVideo) -> VideoSituacao:
        self._exigir("lab_video")
        fonte = self._fonte(dados.fonte_id, _EM_USO)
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
        agora = self._agora()
        video.retirado_em = agora
        video.retirado_por = self._eu
        self._auditar("video_retirado", "lab_video", video.id)
        extracoes = self._db.scalars(
            select(LabExtracao).where(LabExtracao.video_id == video.id).with_for_update()
        ).all()
        for extracao in extracoes:
            if extracao.situacao in EXTRACTION_ACTIVE:
                extracao.situacao = "apagada"
                extracao.estado = None
                extracao.atualizada_em = agora
                extracao.encerrada_em = extracao.encerrada_em or agora
                # Sem as poses, os números da trilha não apontam para ninguém (#310).
                self._db.execute(update(LabTrilha).where(LabTrilha.extracao_id == extracao.id).values(quadros=[]))
                self._db.execute(
                    update(LabSugestao)
                    .where(LabSugestao.extracao_id == extracao.id, LabSugestao.substituida_em.is_(None))
                    .values(substituida_em=agora)
                )
                self._auditar("poses_apagadas", "lab_extracao", extracao.id)
        if extracoes:
            armazenamento = self._armazenamento
            if armazenamento is None:
                raise ErroMidia("armazenamento-nao-configurado")
            # Depois do commit: no pior caso sobra um arquivo, que a limpeza apaga, nunca uma extração sem as poses.
            ids = [extracao.id for extracao in extracoes]
            self._db.commit()
            for extracao_id in ids:
                armazenamento.remover_extracao(extracao_id)
        return self._ler(video_id)

    def marcar_nao_serve(self, video_id: uuid.UUID, motivo: str) -> VideoSituacao:
        """A pessoa diz que o vídeo não serve (LE8). Marcar de novo troca o motivo."""
        self._exigir("lab_video", video_id)
        video = self._video(video_id)
        video.nao_serve_motivo = motivo
        video.nao_serve_em = self._agora()
        video.nao_serve_por = self._eu
        self._auditar("video_nao_serve", "lab_video", video.id)
        return self._ler(video.id)

    def desfazer_nao_serve(self, video_id: uuid.UUID) -> VideoSituacao:
        self._exigir("lab_video", video_id)
        video = self._video(video_id)
        if video.nao_serve_em is None:
            raise ErroLaboratorio("video-sem-marca")
        video.nao_serve_motivo = video.nao_serve_em = video.nao_serve_por = None
        self._auditar("video_volta_a_servir", "lab_video", video.id)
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
        for linha in self._db.execute(consulta_dos_videos().order_by(LabVideo.criado_em, LabVideo.id)):
            video, motivos = linha[0], self._motivos(linha)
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
