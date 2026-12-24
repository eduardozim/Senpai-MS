"""Transmissão ao vivo dos keypoints de cada câmera (F08-06a, #223; decisões L2 a L8).

- **Abertura** (L3 e L4): pela API, só o titular da sessão, com os pesos configurados e o consentimento de serviço
  vigente, como no envio do arquivo. Até 4 transmissões abertas por sessão; a sessão fica travada (`FOR UPDATE`)
  enquanto se conta.
- **Lotes** (L3 e L4): cada lote traz quadros `pose.v1` e o instante da captura de cada um, já no relógio do servidor
  (o navegador o acerta pela troca de relógio do WebSocket, L5). Cada quadro passa pelo mesmo validador do envio do
  arquivo, que continua de onde parou (`ValidadorPoses.retomar`). Quadro repetido (`frame_index` até o último aceito,
  o reenvio depois de uma reconexão) é ignorado. Quadro inválido, ou passar do limite do NDJSON, encerra a transmissão
  como `falhou`, com o código.
- **Armazenamento** (L8): os quadros aceitos de cada lote viram um pedaço cifrado (`chave_pedaco`). O pedaço é gravado
  antes da linha mudar: se a API cair no meio, o pedaço sem linha é regravado pelo lote seguinte.
- **Fim** (L2, L6 e L8): os pedaços passam de novo por `poses.receber`, inteiros, e viram uma `pose_ref` com gzip e
  SHA-256, como no envio do arquivo. Com um vídeo gravado junto, a pose aponta o vídeo, e o deslocamento do vídeo
  passa a ser a diferença de início para a primeira câmera da sessão (L5), se couber nos 10 minutos; a pessoa ainda
  o ajusta na grade. A análise é pedida pelo navegador, como no envio do arquivo.
- **Inatividade** (L8): sem mensagem por 10 minutos, a transmissão é abandonada aqui, na próxima mensagem, ou pela
  limpeza; os pedaços são apagados. Cancelar também apaga.
- **Uma instância** (L8): a trava da linha serializa as mensagens de uma transmissão no banco; com mais de uma
  instância da API, a pasta dos objetos precisa ser a mesma.
- **Fonte RTSP** (F08-08b, #233; ADR 0016): o titular põe, troca ou tira o endereço do celular enquanto a transmissão
  está aberta (`aberta_para_fonte`); o gateway em si fica em `midia.gateway`, sem banco.
- **Auditoria:** `transmissao.iniciada`, `transmissao.concluida` (com `pose.enviada`), `transmissao.cancelada` e
  `transmissao.fonte_rtsp` (o endereço nunca entra); só IDs.
"""

from __future__ import annotations

import json
import math
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select

from senpai_backend.armazenamento.local import chave_pedaco, chave_pose, contexto_pose, contexto_transmissao
from senpai_backend.dojos.servico import Acesso
from senpai_backend.midia import poses
from senpai_backend.midia.erros import ErroMidia
from senpai_backend.midia.servico import KENDOCA, Midia
from senpai_backend.models.dominio import (
    TRANSMISSION_IDLE_MINUTES,
    TRANSMISSIONS_PER_SESSION,
    VIDEO_OFFSET_MAX_MS,
    PoseRef,
    SessaoAnalise,
    Transmissao,
)
from senpai_backend.privacidade.erros import ErroPrivacidade
from senpai_backend.privacidade.servico import vigente as consentimento_vigente

# Quadros por lote: o tamanho do buffer do navegador (L3).
LOTE_MAXIMO = 300
INATIVIDADE = timedelta(minutes=TRANSMISSION_IDLE_MINUTES)
# Histograma da latência (L7): faixas de 10 ms até 10 s; acima disso, a última faixa.
FAIXA_MS = 10
ULTIMA_FAIXA = 1000
# Instantes da captura em ms desde 1970, no relógio do servidor: até o fim do ano 9999.
_INSTANTE_MAXIMO = 253_402_300_800_000
_EPOCA = datetime(1970, 1, 1, tzinfo=UTC)


class FalhaTransmissao(ErroMidia):
    """O erro encerrou a transmissão, ou ela já estava encerrada: o WebSocket fecha depois de avisar."""


@dataclass(frozen=True)
class Lote:
    quadros: list[Any]
    capturados_ms: list[int]
    # Contadores do navegador desde o início (L7): o maior valor recebido vale.
    descartados: int
    pulados: int


@dataclass(frozen=True)
class Metricas:
    recebidos: int
    descartados: int
    pulados: int
    reconexoes: int
    latencia_p50_ms: float | None
    latencia_p95_ms: float | None
    fps: float | None


def _percentil(faixas: dict[str, Any], fracao: float) -> float | None:
    contagem = sorted((int(faixa), int(n)) for faixa, n in faixas.items())
    total = sum(n for _, n in contagem)
    if total == 0:
        return None
    alvo = math.ceil(total * fracao)
    acumulado = 0
    for faixa, n in contagem:
        acumulado += n
        if acumulado >= alvo:
            return float((faixa + 1) * FAIXA_MS)  # o limite de cima da faixa
    raise AssertionError  # pragma: no cover - o acumulado chega ao total


def metricas(transmissao: Transmissao) -> Metricas:
    """As métricas da câmera (L7), no relógio do servidor. A latência é a do limite de cima da faixa de 10 ms."""
    fps = None
    estado = transmissao.estado
    if estado is not None and transmissao.quadros > 1:
        duracao = float(estado["anterior"]["timestamp_ms"]) - float(estado["inicio_ms"])
        if duracao > 0:
            fps = round((transmissao.quadros - 1) * 1000 / duracao, 3)
    return Metricas(
        recebidos=transmissao.quadros,
        descartados=transmissao.descartados,
        pulados=transmissao.pulados,
        reconexoes=max(transmissao.conexoes - 1, 0),
        latencia_p50_ms=_percentil(transmissao.latencias, 0.5),
        latencia_p95_ms=_percentil(transmissao.latencias, 0.95),
        fps=fps,
    )


def _linha(quadro: Any) -> bytes:
    try:
        return json.dumps(quadro, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    except (TypeError, ValueError):
        raise ErroMidia("pose-invalida", motivo="json") from None


def _inicio(capturado_ms: int, timestamp_ms: float, quadro: int) -> datetime:
    """O instante do `timestamp_ms` zero da câmera, no relógio do servidor (L5)."""
    inicio_ms = capturado_ms - float(timestamp_ms)
    if not 0 <= inicio_ms < _INSTANTE_MAXIMO:
        raise ErroMidia("pose-invalida", quadro=quadro, motivo="tempo")
    return _EPOCA + timedelta(milliseconds=inicio_ms)


def _repetido(quadro: Any, ultimo: int | None) -> bool:
    if ultimo is None or not isinstance(quadro, dict):
        return False
    indice = quadro.get("frame_index")
    return isinstance(indice, int) and not isinstance(indice, bool) and indice <= ultimo


class Transmissoes(Midia):
    # --- Auxiliares ------------------------------------------------------------------------------------------

    def _minha(self, dojo_id: uuid.UUID, transmissao_id: uuid.UUID, *, travar: bool) -> tuple[Acesso, Transmissao]:
        acesso = self._abrir(dojo_id, KENDOCA)
        consulta = select(Transmissao).where(Transmissao.id == transmissao_id)
        transmissao = self._db.scalar(consulta.with_for_update() if travar else consulta)
        if transmissao is None or transmissao.dojo_id != acesso.dojo.id:
            raise self._dojos.negar("nao-encontrado", acesso.dojo.id, "transmissao", transmissao_id)
        if transmissao.criada_por != self._eu:
            raise self._dojos.negar("sem-permissao", acesso.dojo.id, "transmissao", transmissao_id)
        return acesso, transmissao

    def _marcar(self, transmissao: Transmissao, situacao: str, erro: str | None = None) -> None:
        agora = self._agora()
        transmissao.situacao = situacao
        transmissao.erro = erro
        transmissao.encerrada_em = agora
        transmissao.atualizada_em = agora

    def _encerrar(self, transmissao: Transmissao, situacao: str, erro: str | None = None) -> None:
        """Grava o encerramento e só depois apaga os pedaços: no pior caso sobra um pedaço, nunca uma linha aberta
        apontando para pedaços apagados."""
        self._marcar(transmissao, situacao, erro)
        pedacos = (transmissao.dojo_id, transmissao.id, transmissao.lotes)
        self._db.commit()
        self._armazenamento.remover_pedacos(*pedacos)

    def _aberta(self, transmissao: Transmissao) -> None:
        if transmissao.situacao == "aberta" and transmissao.atualizada_em < self._agora() - INATIVIDADE:
            self._encerrar(transmissao, "abandonada")
        if transmissao.situacao != "aberta":
            raise FalhaTransmissao("transmissao-encerrada")

    def _pedacos(self, transmissao: Transmissao) -> Iterator[bytes]:
        for numero in range(transmissao.lotes):
            chave = chave_pedaco(transmissao.dojo_id, transmissao.id, numero)
            yield from self._armazenamento.abrir(chave, contexto_transmissao(transmissao.id)).trechos()

    # --- Casos de uso ----------------------------------------------------------------------------------------

    def abrir_transmissao(self, dojo_id: uuid.UUID, sessao_id: uuid.UUID) -> Transmissao:
        if not self._config.pesos:
            raise ErroMidia("pose-nao-configurada")
        sessao = self._sessao(self._abrir(dojo_id, KENDOCA), sessao_id)
        if consentimento_vigente(self._db, self._eu, dojo_id, "servico") is None:
            raise ErroPrivacidade("consentimento-ausente")
        # Trava a sessão: duas aberturas ao mesmo tempo não passam do limite.
        self._db.execute(select(SessaoAnalise.id).where(SessaoAnalise.id == sessao.id).with_for_update())
        abertas = self._db.scalar(
            select(func.count())
            .select_from(Transmissao)
            .where(
                Transmissao.sessao_id == sessao.id,
                Transmissao.situacao == "aberta",
                Transmissao.atualizada_em >= self._agora() - INATIVIDADE,
            )
        )
        if (abertas or 0) >= TRANSMISSIONS_PER_SESSION:
            raise ErroMidia("limite-transmissoes")
        transmissao = Transmissao(
            id=uuid.uuid4(),
            dojo_id=dojo_id,
            sessao_id=sessao.id,
            criada_por=self._eu,
            situacao="aberta",
            quadros=0,
            lotes=0,
            bytes=0,
            descartados=0,
            pulados=0,
            conexoes=0,
            latencias={},
            atualizada_em=self._agora(),
        )
        self._db.add(transmissao)
        self._db.flush()
        self._dojos.auditar("transmissao.iniciada", dojo_id, "transmissao", transmissao.id)
        return transmissao

    def ver_transmissao(self, dojo_id: uuid.UUID, transmissao_id: uuid.UUID) -> Transmissao:
        return self._minha(dojo_id, transmissao_id, travar=False)[1]

    def conectar(self, dojo_id: uuid.UUID, transmissao_id: uuid.UUID) -> Transmissao:
        """Uma conexão do WebSocket (a primeira ou uma reconexão): conta, e a transmissão precisa estar aberta."""
        _, transmissao = self._minha(dojo_id, transmissao_id, travar=True)
        self._aberta(transmissao)
        transmissao.conexoes += 1
        transmissao.atualizada_em = self._agora()
        return transmissao

    def retomar(self, dojo_id: uuid.UUID, transmissao_id: uuid.UUID) -> Transmissao:
        _, transmissao = self._minha(dojo_id, transmissao_id, travar=True)
        self._aberta(transmissao)
        transmissao.atualizada_em = self._agora()
        return transmissao

    def receber_lote(self, dojo_id: uuid.UUID, transmissao_id: uuid.UUID, lote: Lote, chegada_ms: int) -> Transmissao:
        _, transmissao = self._minha(dojo_id, transmissao_id, travar=True)
        self._aberta(transmissao)
        if not self._config.pesos:
            raise ErroMidia("pose-nao-configurada")
        validador = poses.ValidadorPoses.retomar(self._config.pesos, None, transmissao.estado, transmissao.quadros)
        conteudo = bytearray()
        latencias = dict(transmissao.latencias)
        ultimo = transmissao.ultimo_quadro
        inicio = transmissao.inicio_em
        primeiro_ms = None if transmissao.estado is None else transmissao.estado["inicio_ms"]
        try:
            for quadro, capturado_ms in zip(lote.quadros, lote.capturados_ms, strict=True):
                if _repetido(quadro, ultimo):
                    continue
                linha = _linha(quadro)
                if len(linha) > poses.LINHA_MAXIMA:
                    raise ErroMidia("pose-invalida", quadro=validador.quadros, motivo="linha-longa")
                lido = validador.linha(linha)
                assert lido is not None  # a linha não está em branco: é um objeto JSON
                conteudo += linha + b"\n"
                ultimo = int(lido["frame_index"])
                if inicio is None:
                    inicio = _inicio(capturado_ms, lido["timestamp_ms"], validador.quadros - 1)
                    primeiro_ms = lido["timestamp_ms"]
                faixa = str(min(max(chegada_ms - capturado_ms, 0) // FAIXA_MS, ULTIMA_FAIXA))
                latencias[faixa] = latencias.get(faixa, 0) + 1
            if transmissao.bytes + len(conteudo) > poses.DESCOMPRIMIDO_MAXIMO:
                raise ErroMidia("objeto-grande")
        except ErroMidia as erro:
            self._encerrar(transmissao, "falhou", erro.codigo)
            raise FalhaTransmissao(erro.codigo, quadro=erro.quadro, motivo=erro.motivo) from None
        if conteudo:
            chave = chave_pedaco(transmissao.dojo_id, transmissao.id, transmissao.lotes)
            with self._armazenamento.gravar(chave, contexto_transmissao(transmissao.id)) as cifrador:
                cifrador.escrever(bytes(conteudo))
            estado = validador.estado()
            assert estado is not None
            transmissao.estado = estado | {"inicio_ms": primeiro_ms}
            transmissao.quadros = validador.quadros
            transmissao.lotes += 1
            transmissao.bytes += len(conteudo)
            transmissao.ultimo_quadro = ultimo
            transmissao.inicio_em = inicio
            transmissao.latencias = latencias
        transmissao.descartados = max(transmissao.descartados, lote.descartados)
        transmissao.pulados = max(transmissao.pulados, lote.pulados)
        transmissao.atualizada_em = self._agora()
        return transmissao

    def concluir_transmissao(
        self, dojo_id: uuid.UUID, transmissao_id: uuid.UUID, video_id: uuid.UUID | None
    ) -> Transmissao:
        """Fecha a transmissão e cria a pose (L8). Um vídeo que não serve responde o erro sem encerrar: a pessoa pode
        concluir de novo, sem ele."""
        acesso, transmissao = self._minha(dojo_id, transmissao_id, travar=True)
        self._aberta(transmissao)
        if not self._config.pesos:
            raise ErroMidia("pose-nao-configurada")
        dimensoes = None
        video = None
        if video_id is not None:
            video = self._video(acesso, video_id)
            if video.sessao_id != transmissao.sessao_id:
                raise self._dojos.negar("nao-encontrado", dojo_id, "video", video_id)
            if video.situacao not in ("pendente", "disponivel"):
                raise ErroMidia("video-indisponivel")
            dimensoes = (video.largura, video.altura)
            imagem = None if transmissao.estado is None else transmissao.estado["primeiro"]["image"]
            if imagem is not None and (imagem["width"], imagem["height"]) != dimensoes:
                raise ErroMidia("pose-invalida", motivo="dimensoes")
        pose_id = uuid.uuid4()
        chave = chave_pose(dojo_id, pose_id)
        try:
            with self._armazenamento.gravar(chave, contexto_pose(pose_id)) as cifrador:
                recebido = poses.receber(
                    self._pedacos(transmissao),
                    comprimido=False,
                    saida=cifrador.escrever,
                    validador=poses.ValidadorPoses(self._config.pesos, dimensoes),
                    limite=poses.DESCOMPRIMIDO_MAXIMO,
                )
        except ErroMidia as erro:
            self._encerrar(transmissao, "falhou", erro.codigo)
            raise FalhaTransmissao(erro.codigo, quadro=erro.quadro, motivo=erro.motivo) from None
        ref = PoseRef(
            id=pose_id,
            dojo_id=dojo_id,
            sessao_id=transmissao.sessao_id,
            video_id=video_id,
            storage_ref=chave,
            sha256=recebido.sha256,
            quadros=recebido.quadros,
            modelo_sha256=recebido.modelo_sha256,
        )
        deslocamento = None if video is None else self._deslocamento(transmissao)
        if video is not None and deslocamento is not None:
            video.deslocamento_ms = deslocamento
        self._db.add(ref)
        self._db.flush()
        # A situação muda junto com a pose (`ck_transmissao_pose`).
        self._marcar(transmissao, "concluida")
        transmissao.pose_id = pose_id
        transmissao.video_id = video_id
        self._dojos.auditar("pose.enviada", dojo_id, "pose", pose_id)
        self._dojos.auditar("transmissao.concluida", dojo_id, "transmissao", transmissao.id)
        self._encerrar(transmissao, "concluida")
        return transmissao

    def _deslocamento(self, transmissao: Transmissao) -> Decimal | None:
        """Diferença de início para a primeira câmera da sessão que já começou (L5), se couber nos 10 minutos."""
        assert transmissao.inicio_em is not None  # a pose tem ao menos um quadro
        primeira = self._db.scalar(
            select(Transmissao.inicio_em)
            .where(Transmissao.sessao_id == transmissao.sessao_id, Transmissao.inicio_em.is_not(None))
            .order_by(Transmissao.criada_em, Transmissao.id)
            .limit(1)
        )
        assert primeira is not None  # ao menos esta
        diferenca = Decimal((transmissao.inicio_em - primeira) / timedelta(milliseconds=1)).quantize(Decimal("0.001"))
        return diferenca if abs(diferenca) <= VIDEO_OFFSET_MAX_MS else None

    def cancelar_transmissao(self, dojo_id: uuid.UUID, transmissao_id: uuid.UUID) -> Transmissao:
        """Cancela e apaga os quadros recebidos (L3)."""
        _, transmissao = self._minha(dojo_id, transmissao_id, travar=True)
        self._aberta(transmissao)
        self._dojos.auditar("transmissao.cancelada", dojo_id, "transmissao", transmissao.id)
        self._encerrar(transmissao, "cancelada")
        return transmissao

    def aberta_para_fonte(self, dojo_id: uuid.UUID, transmissao_id: uuid.UUID, *, auditar: bool) -> Transmissao:
        """A própria transmissão, aberta, para pôr, trocar ou tirar a fonte RTSP (B3). `auditar` registra o cadastro."""
        _, transmissao = self._minha(dojo_id, transmissao_id, travar=True)
        self._aberta(transmissao)
        if auditar:
            self._dojos.auditar("transmissao.fonte_rtsp", dojo_id, "transmissao", transmissao.id)
        return transmissao


def instante_valido(valor: Any) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool) and 0 <= valor < _INSTANTE_MAXIMO
