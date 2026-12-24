"""Casos de uso de sessões, vídeos e keypoints (F06-05, #112; decisões R1 a R9).

- **Permissões** (matriz do plano): só o kendoca cria sessão e envia vídeo e keypoints, e só vê os próprios. O
  administrador da plataforma não tem acesso. Professor e gestor veem a sessão com o compartilhamento vigente, e a
  URL de leitura do vídeo só com o escopo `videos` (F06-07a, #116; T1 e T2); não enviam nem descartam.
- **Respostas negadas** (Q8): dojo de que a pessoa não participa, ou recurso de outro dojo, responde
  `nao-encontrado`; no próprio dojo, recurso de outra pessoa ou sem o papel, `sem-permissao`. Toda negação gera
  `acesso.negado` na auditoria.
- **Envio do vídeo** (R3), em três passos, no formato do S3:
  1. `criar_video`: o navegador declara SHA-256, tamanho, tipo e dimensões; o vídeo fica `pendente`, e a resposta
     traz a URL de envio;
  2. `receber_video`: a URL recebe o arquivo, sem tocar no banco, e confere tamanho, tipo e SHA-256 enquanto grava;
  3. `concluir_video`: decifra o temporário, confere de novo e move para o lugar definitivo.
- **Treino:** todo vídeo enviado aqui é `proprio`, com treino bloqueado.
- **Vários vídeos** (F08-03, #211; D1, revista em #213): a sessão aceita até 4 vídeos, na luta e no treino. Só a luta
  terá fusão (F08-05); no treino, os outros ângulos são só para ver (EE11). O vídeo expirado não conta; o descartado conta, porque pode já ter análise. A sessão fica travada (`FOR UPDATE`) enquanto o vídeo é
  criado, para dois envios ao mesmo tempo não passarem do limite. Cada vídeo tem o seu deslocamento em ms (II4), que
  só o titular muda, e a data da gravação, se o navegador a leu do arquivo.
- **Consentimento** (F06-07c1, #118; T6): criar o vídeo exige o consentimento de serviço vigente do kendoca no dojo
  (do menor, concedido pelo responsável) e a declaração, na versão vigente, de que os terceiros filmados autorizaram o
  uso. O vídeo guarda os dois. Os keypoints ainda não exigem o consentimento: fica para decisão.
- **Keypoints por URL** (F07-06a, #150; EE2): a URL de leitura entrega o NDJSON guardado, com gzip, ao titular e a
  quem tem o compartilhamento com o escopo `videos`, a mesma regra do vídeo (resposta 2a do responsável): os keypoints
  também são dados do corpo da pessoa.
- **Auditoria:** só IDs e ação; nunca hash, nome ou conteúdo.
"""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from senpai_backend.armazenamento.cifra import ObjetoCorrompido
from senpai_backend.armazenamento.local import (
    ArmazenamentoLocal,
    chave_pose,
    chave_temporaria,
    chave_video,
    contexto_pose,
    contexto_video,
)
from senpai_backend.armazenamento.urls import Permissao, Urls
from senpai_backend.compartilhamento import acesso as leitura
from senpai_backend.dojos.servico import TODOS, Acesso, Dojos
from senpai_backend.midia import poses
from senpai_backend.midia.config import ConfigMidia
from senpai_backend.midia.erros import ErroMidia
from senpai_backend.models.dominio import VIDEOS_PER_SESSION, Analise, PoseRef, SessaoAnalise, Tarefa, Video
from senpai_backend.privacidade import termos
from senpai_backend.privacidade.erros import ErroPrivacidade
from senpai_backend.privacidade.servico import vigente as consentimento_vigente

VALIDADE_ENVIO = timedelta(minutes=15)
VALIDADE_LEITURA = timedelta(minutes=5)
KENDOCA = frozenset({"kendoca"})
CAMINHO_OBJETOS = "/api/v1/objetos"
# Os keypoints ficam guardados em NDJSON com gzip (`poses.receber`); a URL de leitura os entrega assim.
TIPO_POSE = "application/x-ndjson"

# Bytes iniciais de cada tipo aceito (R4): MP4 tem `ftyp` nos bytes 4 a 8; WebM começa com o cabeçalho EBML. As fotos
# de ficha da preparação física (ADR 0013): JPEG começa com SOI, PNG com a assinatura de 8 bytes e WebP é RIFF/WEBP.
ASSINATURA_MINIMA = 12


def assinatura_confere(tipo_midia: str, inicio: bytes) -> bool:
    if tipo_midia == "video/mp4":
        return inicio[4:8] == b"ftyp"
    if tipo_midia == "video/webm":
        return inicio[:4] == b"\x1a\x45\xdf\xa3"
    if tipo_midia == "image/jpeg":
        return inicio[:3] == b"\xff\xd8\xff"
    if tipo_midia == "image/png":
        return inicio[:8] == b"\x89PNG\r\n\x1a\n"
    if tipo_midia == "image/webp":
        return inicio[:4] == b"RIFF" and inicio[8:12] == b"WEBP"
    return False


@dataclass(frozen=True)
class UrlTemporaria:
    url: str
    metodo: str
    expira_em: datetime


@dataclass(frozen=True)
class Envio:
    video: Video
    url: UrlTemporaria


@dataclass(frozen=True)
class AnaliseDaSessao:
    analise: Analise
    # Aka e Shiro trocados em relação ao rastreamento, pelos parâmetros da tarefa que criou a análise (F07-06a).
    lados_invertidos: bool


@dataclass(frozen=True)
class DetalheSessao:
    sessao: SessaoAnalise
    videos: list[Video]
    poses: list[PoseRef]
    # As análises da sessão, da mais antiga para a mais nova (F08-04b, #217): a tela liga cada uma ao seu vídeo.
    analises: list[AnaliseDaSessao]


def receber_video(armazenamento: ArmazenamentoLocal, permissao: Permissao, trechos: Iterable[bytes]) -> None:
    """Passo 2 do envio: grava o temporário cifrado. Nada fica no disco se tamanho, tipo ou SHA-256 não baterem."""
    assert permissao.tamanho is not None and permissao.sha256 is not None
    inicio = bytearray()
    with armazenamento.gravar(permissao.chave, permissao.contexto.encode()) as cifrador:
        for trecho in trechos:
            if cifrador.tamanho + len(trecho) > permissao.tamanho:
                raise ErroMidia("objeto-grande")
            if len(inicio) < ASSINATURA_MINIMA:
                inicio += trecho[: ASSINATURA_MINIMA - len(inicio)]
                if len(inicio) >= ASSINATURA_MINIMA and not assinatura_confere(permissao.tipo_midia, bytes(inicio)):
                    raise ErroMidia("tipo-midia-invalido")
            cifrador.escrever(trecho)
        if len(inicio) < ASSINATURA_MINIMA:
            raise ErroMidia("tipo-midia-invalido")
        if cifrador.tamanho != permissao.tamanho or cifrador.sha256 != permissao.sha256:
            raise ErroMidia("objeto-divergente")


class Midia:
    def __init__(
        self,
        db: Session,
        dojos: Dojos,
        armazenamento: ArmazenamentoLocal,
        urls: Urls,
        config: ConfigMidia,
        agora: Callable[[], datetime],
    ) -> None:
        self._db = db
        self._dojos = dojos
        self._eu = dojos.usuario_id
        self._armazenamento = armazenamento
        self._urls = urls
        self._config = config
        self._agora = agora

    # --- Auxiliares ------------------------------------------------------------------------------------------

    def _abrir(self, dojo_id: uuid.UUID, permitidos: frozenset[str]) -> Acesso:
        return self._dojos.abrir(dojo_id, permitidos, administrador=False)

    def _sessao(self, acesso: Acesso, sessao_id: uuid.UUID, escopo: leitura.Escopo | None = None) -> SessaoAnalise:
        """Sem `escopo`, só o titular; com ele, também quem tem o compartilhamento vigente."""
        sessao = self._db.get(SessaoAnalise, sessao_id)
        if sessao is None or sessao.dojo_id != acesso.dojo.id:
            raise self._dojos.negar("nao-encontrado", acesso.dojo.id, "sessao", sessao_id)
        if escopo is not None:
            leitura.conferir(self._db, self._dojos, acesso, sessao.criada_por, escopo, "sessao", sessao_id)
        elif sessao.criada_por != self._eu:
            raise self._dojos.negar("sem-permissao", acesso.dojo.id, "sessao", sessao_id)
        return sessao

    def _video(self, acesso: Acesso, video_id: uuid.UUID, escopo: leitura.Escopo | None = None) -> Video:
        video = self._db.get(Video, video_id)
        if video is None or video.dojo_id != acesso.dojo.id:
            raise self._dojos.negar("nao-encontrado", acesso.dojo.id, "video", video_id)
        # Vídeo sem sessão não tem titular: ninguém o alcança por aqui.
        sessao = None if video.sessao_id is None else self._db.get(SessaoAnalise, video.sessao_id)
        titular = None if sessao is None else sessao.criada_por
        if escopo is not None:
            leitura.conferir(self._db, self._dojos, acesso, titular, escopo, "video", video_id)
        elif titular != self._eu:
            raise self._dojos.negar("sem-permissao", acesso.dojo.id, "video", video_id)
        return video

    def _url(self, permissao: Permissao, metodo: str) -> UrlTemporaria:
        expira = datetime.fromtimestamp(permissao.expira, self._agora().tzinfo)
        return UrlTemporaria(f"{CAMINHO_OBJETOS}/{self._urls.emitir(permissao)}", metodo, expira)

    def _recusar(self, erro: ErroMidia, acao: str, dojo_id: uuid.UUID, alvo_tipo: str, alvo_id: uuid.UUID) -> ErroMidia:
        """Audita a recusa e grava antes do erro, que desfaz o resto da transação."""
        self._dojos.auditar(acao, dojo_id, alvo_tipo, alvo_id)
        self._db.commit()
        return erro

    # --- Sessões ---------------------------------------------------------------------------------------------

    def criar_sessao(
        self, dojo_id: uuid.UUID, tipo: str, inicio: datetime | None, lado: str | None = None
    ) -> SessaoAnalise:
        self._abrir(dojo_id, KENDOCA)
        sessao = SessaoAnalise(
            id=uuid.uuid4(), dojo_id=dojo_id, tipo=tipo, criada_por=self._eu, inicio=inicio, lado=lado
        )
        self._db.add(sessao)
        self._db.flush()
        self._dojos.auditar("sessao.criada", dojo_id, "sessao", sessao.id)
        return sessao

    def mudar_lado(self, dojo_id: uuid.UUID, sessao_id: uuid.UUID, lado: str | None) -> SessaoAnalise:
        """O titular diz se é Aka ou Shiro na luta, ou que não sabe (nulo) (#194). Quem tem o compartilhamento, não."""
        sessao = self._sessao(self._abrir(dojo_id, KENDOCA), sessao_id)
        if sessao.tipo != "luta":
            raise ErroMidia("sessao-nao-e-luta")
        sessao.lado = lado
        self._db.flush()
        self._dojos.auditar("sessao.lado_alterado", dojo_id, "sessao", sessao.id)
        return sessao

    def ver_sessao(self, dojo_id: uuid.UUID, sessao_id: uuid.UUID) -> DetalheSessao:
        sessao = self._sessao(self._abrir(dojo_id, TODOS), sessao_id, "analises")
        videos = self._db.scalars(select(Video).where(Video.sessao_id == sessao.id).order_by(Video.criado_em))
        refs = self._db.scalars(select(PoseRef).where(PoseRef.sessao_id == sessao.id).order_by(PoseRef.criado_em))
        linhas = self._db.execute(
            select(Analise, Tarefa.parametros)
            .outerjoin(Tarefa, Tarefa.analise_id == Analise.id)
            .where(Analise.sessao_id == sessao.id)
            .order_by(Analise.criada_em, Analise.id)
        )
        analises = [
            AnaliseDaSessao(analise, bool(parametros and parametros.get("inverter_lados")))
            for analise, parametros in linhas
        ]
        return DetalheSessao(sessao, list(videos), list(refs), analises)

    # --- Vídeos ----------------------------------------------------------------------------------------------

    def criar_video(
        self,
        dojo_id: uuid.UUID,
        sessao_id: uuid.UUID,
        *,
        sha256: str,
        tamanho: int,
        tipo_midia: str,
        largura: int,
        altura: int,
        fps: Decimal,
        declaracao_terceiros: str,
        deslocamento_ms: Decimal = Decimal(0),
        gravado_em: datetime | None = None,
    ) -> Envio:
        sessao = self._sessao(self._abrir(dojo_id, KENDOCA), sessao_id)
        if declaracao_terceiros != termos.vigente("terceiros", "titular").versao:
            raise ErroPrivacidade("termo-desatualizado")
        consentimento = consentimento_vigente(self._db, self._eu, dojo_id, "servico")
        if consentimento is None:
            raise ErroPrivacidade("consentimento-ausente")
        if tamanho > self._config.video_max_bytes:
            raise ErroMidia("objeto-grande")
        # Trava a sessão até o fim da transação: o segundo envio simultâneo espera e conta o vídeo do primeiro.
        self._db.execute(select(SessaoAnalise.id).where(SessaoAnalise.id == sessao.id).with_for_update())
        ocupados = self._db.scalar(
            select(func.count()).select_from(Video).where(Video.sessao_id == sessao.id, Video.situacao != "expirado")
        )
        if (ocupados or 0) >= VIDEOS_PER_SESSION:
            raise ErroMidia("limite-videos")
        video = Video(
            id=uuid.uuid4(),
            dojo_id=dojo_id,
            sessao_id=sessao.id,
            sha256=sha256,
            tamanho_bytes=tamanho,
            tipo_midia=tipo_midia,
            situacao="pendente",
            largura=largura,
            altura=altura,
            fps=fps,
            origem="proprio",
            licenca="propria",
            bloqueado_treino=True,
            consentimento_id=consentimento.id,
            versao_declaracao_terceiros=declaracao_terceiros,
            deslocamento_ms=deslocamento_ms,
            gravado_em=gravado_em,
        )
        self._db.add(video)
        self._db.flush()
        self._dojos.auditar("video.criado", dojo_id, "video", video.id)
        permissao = Permissao(
            operacao="enviar",
            chave=chave_temporaria(video.id),
            contexto=contexto_video(video.id).decode(),
            expira=int((self._agora() + VALIDADE_ENVIO).timestamp()),
            tipo_midia=tipo_midia,
            tamanho=tamanho,
            sha256=sha256,
        )
        return Envio(video, self._url(permissao, "PUT"))

    def concluir_video(self, dojo_id: uuid.UUID, video_id: uuid.UUID) -> Video:
        video = self._video(self._abrir(dojo_id, KENDOCA), video_id)
        if video.situacao != "pendente":
            raise ErroMidia("video-indisponivel")
        temporario = chave_temporaria(video.id)
        if not self._armazenamento.existe(temporario):
            raise ErroMidia("video-nao-enviado")
        resumo = hashlib.sha256()
        try:
            objeto = self._armazenamento.abrir(temporario, contexto_video(video.id))
            tamanho = objeto.tamanho
            for trecho in objeto.trechos():
                resumo.update(trecho)
        except ObjetoCorrompido:
            tamanho = -1
        if tamanho != video.tamanho_bytes or resumo.hexdigest() != video.sha256:
            self._armazenamento.remover(temporario)
            raise self._recusar(ErroMidia("objeto-divergente"), "video.recusado", dojo_id, "video", video.id)
        final = chave_video(dojo_id, video.id)
        self._armazenamento.mover(temporario, final)
        video.storage_ref = final
        video.situacao = "disponivel"
        video.enviado_em = self._agora()
        self._dojos.auditar("video.enviado", dojo_id, "video", video.id)
        return video

    def mudar_deslocamento(self, dojo_id: uuid.UUID, video_id: uuid.UUID, deslocamento_ms: Decimal) -> Video:
        """O titular ajusta a sincronia do vídeo na sessão (F08-03, #211; II4). Quem tem o compartilhamento, não."""
        video = self._video(self._abrir(dojo_id, KENDOCA), video_id)
        if video.situacao == "expirado":
            raise ErroMidia("video-indisponivel")
        video.deslocamento_ms = deslocamento_ms
        self._db.flush()
        self._dojos.auditar("video.deslocamento_alterado", dojo_id, "video", video.id)
        return video

    def url_video(self, dojo_id: uuid.UUID, video_id: uuid.UUID) -> UrlTemporaria:
        video = self._video(self._abrir(dojo_id, TODOS), video_id, "videos")
        if video.situacao != "disponivel" or video.storage_ref is None:
            raise ErroMidia("video-indisponivel")
        permissao = Permissao(
            operacao="ler",
            chave=video.storage_ref,
            contexto=contexto_video(video.id).decode(),
            expira=int((self._agora() + VALIDADE_LEITURA).timestamp()),
            tipo_midia=video.tipo_midia,
        )
        return self._url(permissao, "GET")

    def descartar_video(self, dojo_id: uuid.UUID, video_id: uuid.UUID) -> None:
        """Apaga o arquivo e mantém o registro, com o hash e a data do descarte (ADR 0003; R9)."""
        video = self._video(self._abrir(dojo_id, TODOS), video_id)
        if video.situacao not in ("pendente", "disponivel"):
            raise ErroMidia("video-indisponivel")
        arquivos = [chave_temporaria(video.id)] + ([video.storage_ref] if video.storage_ref else [])
        video.storage_ref = None
        video.situacao = "descartado"
        video.descartado_em = self._agora()
        self._dojos.auditar("video.descartado", dojo_id, "video", video.id)
        # O banco registra o descarte antes de o arquivo sumir: uma falha depois deixa um arquivo órfão, nunca um
        # registro apontando para um arquivo apagado.
        self._db.commit()
        for chave in arquivos:
            self._armazenamento.remover(chave)

    # --- Keypoints -------------------------------------------------------------------------------------------

    def enviar_poses(
        self,
        dojo_id: uuid.UUID,
        sessao_id: uuid.UUID,
        video_id: uuid.UUID | None,
        trechos: Iterable[bytes],
        *,
        comprimido: bool,
    ) -> PoseRef:
        if not self._config.pesos:
            raise ErroMidia("pose-nao-configurada")
        acesso = self._abrir(dojo_id, KENDOCA)
        sessao = self._sessao(acesso, sessao_id)
        # Keypoints também são dados pessoais do titular: exigem o consentimento de serviço (F06-07c2, #118; P4).
        if consentimento_vigente(self._db, self._eu, dojo_id, "servico") is None:
            raise ErroPrivacidade("consentimento-ausente")
        dimensoes = None
        if video_id is not None:
            video = self._video(acesso, video_id)
            if video.sessao_id != sessao.id:
                raise self._dojos.negar("nao-encontrado", dojo_id, "video", video_id)
            if video.situacao != "disponivel":
                raise ErroMidia("video-indisponivel")
            dimensoes = (video.largura, video.altura)
        pose_id = uuid.uuid4()
        chave = chave_pose(dojo_id, pose_id)
        validador = poses.ValidadorPoses(self._config.pesos, dimensoes)
        try:
            with self._armazenamento.gravar(chave, contexto_pose(pose_id)) as cifrador:
                recebido = poses.receber(
                    trechos,
                    comprimido=comprimido,
                    saida=cifrador.escrever,
                    validador=validador,
                    limite=self._config.pose_max_bytes,
                )
        except ErroMidia as erro:
            raise self._recusar(erro, "pose.recusada", dojo_id, "sessao", sessao.id) from None
        ref = PoseRef(
            id=pose_id,
            dojo_id=dojo_id,
            sessao_id=sessao.id,
            video_id=video_id,
            storage_ref=chave,
            sha256=recebido.sha256,
            quadros=recebido.quadros,
            modelo_sha256=recebido.modelo_sha256,
        )
        self._db.add(ref)
        self._db.flush()
        self._dojos.auditar("pose.enviada", dojo_id, "pose", pose_id)
        return ref

    def url_pose(self, dojo_id: uuid.UUID, pose_id: uuid.UUID) -> UrlTemporaria:
        """URL de leitura dos keypoints guardados (GET, 5 minutos), para os overlays da tela de resultado."""
        acesso = self._abrir(dojo_id, TODOS)
        ref = self._db.get(PoseRef, pose_id)
        if ref is None or ref.dojo_id != acesso.dojo.id:
            raise self._dojos.negar("nao-encontrado", acesso.dojo.id, "pose", pose_id)
        sessao = self._db.get(SessaoAnalise, ref.sessao_id)
        titular = None if sessao is None else sessao.criada_por
        leitura.conferir(self._db, self._dojos, acesso, titular, "videos", "pose", pose_id)
        permissao = Permissao(
            operacao="ler",
            chave=ref.storage_ref,
            contexto=contexto_pose(ref.id).decode(),
            expira=int((self._agora() + VALIDADE_LEITURA).timestamp()),
            tipo_midia=TIPO_POSE,
        )
        return self._url(permissao, "GET")
