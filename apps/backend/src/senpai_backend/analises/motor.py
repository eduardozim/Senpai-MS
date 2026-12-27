"""Análise no servidor sobre os keypoints `pose.v1`, sem a imagem do vídeo (F06-06, #114; S7 e ponto 1).

O navegador envia só os pontos da pose (ADR 0006, decisão 5). Aqui os quadros gravados entram no `ai-engine` pelo
mesmo caminho testado do vídeo (`track_video` e `track_training`): um estimador que só devolve os quadros já
prontos, e quadros sem imagem. Nenhuma regra muda.

- **Sem imagem** (ponto 1): o rastreador não vê a fita vermelha, e Aka e Shiro saem da posição na quadra; o shinai
  é estimado pelo antebraço; no treino, os praticantes são separados só pela posição e pelo corpo. O documento
  ganha a ressalva `sem_imagem`. Medição nas lutas sintéticas do `ai-engine` em docs/F06-backend-apis.md.
- **fps:** medido pelos instantes dos quadros (`measure_fps`), como na leitura de um vídeo. O fps declarado do
  vídeo, quando houver, fica ao lado (`read.container_fps`).
- **Leitura:** o relatório `read` descreve os quadros recebidos: sempre `COMPLETO`, passo 1.
- **Aka e Shiro trocados** (F07-06a, #150; EE3): na correção pedida pelo titular, as duas trilhas do rastreamento
  trocam de lado antes da análise. A pose rastreada não guarda o lado (`TrackedPose`); ele vem só da trilha. As regras
  dos golpes não mudam.
- **Análise fundida** (F08-05a, #219; F1 a F7): cada ângulo é analisado de novo pelo mesmo caminho da luta, com a troca
  de lados da sua análise vigente, e os golpes das câmeras são fundidos por `senpai_ai_engine.fusion.match`. O
  progresso soma os quadros de todos os ângulos.
- **Interrupção no meio da luta** (#252; RC1 a RC3): quando faltam quadros por mais de 1 s, o fps sai só dos trechos com
  imagem, e a falta entra na análise como tempo sem pose (`analises.interrupcoes`). As contagens de quadros continuam só
  com os recebidos, e a ressalva `fps_variavel` continua como antes. O documento traz as faltas em `interruptions`, só
  quando há alguma. No treino (#272; TR1 a TR3), igual; e o intervalo entre golpes que atravessa a falta sai do ritmo.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from typing import Any, Protocol

import senpai_kendo_rules as kr
from senpai_ai_engine.fusion.match import FusionSource, fuse_match, fused_match_document
from senpai_ai_engine.pipeline import (
    MatchAnalysis,
    PipelineError,
    TrackedVideo,
    analyze_tracks,
    match_document,
    track_counts,
    track_video,
)
from senpai_ai_engine.training import analyze_training, segments_from_ms, track_training, training_document
from senpai_schemas import FUSED_MATCH_ANALYSIS_V1, MATCH_ANALYSIS_V1, TRAINING_ANALYSIS_V1, PoseFrame, validate
from senpai_video_engine import COMPLETO, ReadReport
from senpai_video_engine.reader import measure_fps
from senpai_video_engine.source import TIMESTAMPS_FROM_DECODER

from senpai_backend.analises import interrupcoes
from senpai_backend.analises.erros import ErroAnalise

LOTE = 64
SEM_IMAGEM = "sem_imagem"

# PipelineError.code -> falha da tarefa.
_FALHAS_DO_MOTOR = {
    "sem_frames": "sem-quadros",
    "fps_indisponivel": "fps-indisponivel",
    "sem_praticantes": "sem-praticantes",
}


class Controle(Protocol):
    """Cancelamento, reserva e progresso (`analises.fila.Controle`): chamado antes de cada lote de quadros."""

    def raise_if_cancelled(self, frames_read: int = 0) -> None: ...


@dataclass(frozen=True)
class Quadro:
    """Um quadro para o `ai-engine`, sem imagem."""

    index: int
    timestamp_ms: float
    image: None = None


class Reprodutor:
    """Estimador que devolve os quadros `pose.v1` já recebidos, na ordem em que foram pedidos."""

    def __init__(self, quadros: Sequence[PoseFrame]) -> None:
        self._quadros = iter(quadros)

    def predict(
        self, frames: Sequence[Any], source_id: str, frame_indices: Sequence[int], timestamps_ms: Sequence[float]
    ) -> list[PoseFrame]:
        return [next(self._quadros) for _ in frame_indices]


def ler_quadros(trechos: Iterable[bytes]) -> list[PoseFrame]:
    """NDJSON decifrado -> quadros. O envio (F06-05) já validou o contrato; aqui só se confere de novo a forma."""
    quadros: list[PoseFrame] = []
    resto = b""
    try:
        for trecho in trechos:
            linhas = (resto + trecho).split(b"\n")
            resto = linhas.pop()
            quadros.extend(PoseFrame.from_dict(json.loads(linha)) for linha in linhas if linha.strip())
        if resto.strip():
            quadros.append(PoseFrame.from_dict(json.loads(resto)))
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ErroAnalise("keypoints-ilegiveis") from None
    return quadros


def _lotes(quadros: Sequence[PoseFrame]) -> Iterator[list[Quadro]]:
    for inicio in range(0, len(quadros), LOTE):
        yield [Quadro(q.frame_index, q.timestamp_ms) for q in quadros[inicio : inicio + LOTE]]


def leitura(quadros: Sequence[PoseFrame], fps_declarado: float | None) -> ReadReport:
    instantes = [q.timestamp_ms for q in quadros]
    fps, origem, variavel = measure_fps(instantes, fps_declarado, 1, TIMESTAMPS_FROM_DECODER)
    if fps is None:
        raise ErroAnalise("fps-indisponivel")
    return ReadReport(
        status=COMPLETO,
        reason=None,
        frames_kept=len(quadros),
        frames_consumed=None,
        container_frame_count=None,
        frame_step=1,
        fps=fps,
        fps_source=origem,
        container_fps=fps_declarado,
        variable_fps=variavel,
        first_timestamp_ms=instantes[0],
        last_timestamp_ms=instantes[-1],
    )


def _sem_imagem(documento: dict[str, Any], esquema: str) -> dict[str, Any]:
    documento["flags"] = [*documento["flags"], SEM_IMAGEM]
    validate(documento, esquema)
    return documento


def analisar_luta(
    quadros: Sequence[PoseFrame],
    perfil: kr.ProfileVersion,
    *,
    fps_declarado: float | None,
    video_sha256: str | None,
    controle: Controle | None = None,
    inverter_lados: bool = False,
) -> dict[str, Any]:
    """Documento `match-analysis.v1`, com a ressalva `sem_imagem`; com `inverter_lados`, Aka e Shiro trocados."""
    _conferir_perfil(perfil)
    luta = _analise_da_luta(quadros, perfil, fps_declarado, controle, inverter_lados)
    documento = match_document(luta.analise, luta.lido, video_sha256)
    documento["tracking"] = {
        "frames": len(luta.recebido),
        "aka": track_counts(luta.recebido.aka),
        "shiro": track_counts(luta.recebido.shiro),
    }
    _com_interrupcoes(documento, luta.faltas)
    return _sem_imagem(documento, MATCH_ANALYSIS_V1)


def _conferir_perfil(perfil: kr.ProfileVersion) -> None:
    try:
        kr.validate_profile(perfil.config)
    except kr.ProfileGovernanceError:
        raise ErroAnalise("perfil-invalido") from None


def _leitura_com_faltas(
    quadros: Sequence[PoseFrame], fps_declarado: float | None
) -> tuple[ReadReport, tuple[interrupcoes.Interrupcao, ...]]:
    """A leitura, com o fps só dos trechos com imagem, e as faltas de mais de 1 s."""
    lido = leitura(quadros, fps_declarado)
    instantes = [q.timestamp_ms for q in quadros]
    faltas = interrupcoes.encontrar(instantes)
    if faltas:
        abertos = interrupcoes.abrir_instantes(instantes, faltas)
        lido = replace(lido, fps=measure_fps(abertos, fps_declarado, 1, TIMESTAMPS_FROM_DECODER)[0])
    return lido, faltas


@dataclass(frozen=True)
class _Luta:
    analise: MatchAnalysis
    lido: ReadReport
    recebido: TrackedVideo  # só os quadros recebidos, sem as interrupções abertas
    faltas: tuple[interrupcoes.Interrupcao, ...]


def _com_interrupcoes(destino: dict[str, Any], faltas: Sequence[interrupcoes.Interrupcao]) -> None:
    if faltas:
        destino["interruptions"] = [{"start_ms": f.inicio_ms, "end_ms": f.fim_ms} for f in faltas]


def _analise_da_luta(
    quadros: Sequence[PoseFrame],
    perfil: kr.ProfileVersion,
    fps_declarado: float | None,
    controle: Controle | None,
    inverter_lados: bool,
) -> _Luta:
    if not quadros:
        raise ErroAnalise("sem-quadros")
    lido, faltas = _leitura_com_faltas(quadros, fps_declarado)
    assert lido.fps is not None
    try:
        rastreado = track_video(
            _lotes(quadros),
            Reprodutor(quadros),
            quadros[0].source_id,
            cancel=controle,
        )
        if inverter_lados:
            rastreado = replace(rastreado, aka=rastreado.shiro, shiro=rastreado.aka)
        analise = analyze_tracks(interrupcoes.abrir_rastreado(rastreado, faltas), lido.fps, perfil)
    except PipelineError as erro:
        raise ErroAnalise(_FALHAS_DO_MOTOR.get(erro.code, "erro-interno")) from None
    return _Luta(analise, lido, rastreado, faltas)


@dataclass(frozen=True)
class Angulo:
    """Um ângulo da análise fundida, com os valores do momento do pedido (F3)."""

    quadros: Sequence[PoseFrame]
    video_id: str
    analise_id: str
    numero: int
    fps_declarado: float | None
    video_sha256: str | None
    deslocamento_ms: float
    inverter_lados: bool


class _ControleSomado:
    """Progresso da fusão: os quadros já lidos dos ângulos anteriores mais os do ângulo atual."""

    def __init__(self, controle: Controle, base: int) -> None:
        self._controle = controle
        self._base = base

    def raise_if_cancelled(self, frames_read: int = 0) -> None:
        self._controle.raise_if_cancelled(self._base + frames_read)


def fundir_luta(
    angulos: Sequence[Angulo], perfil: kr.ProfileVersion, *, controle: Controle | None = None
) -> dict[str, Any]:
    """Documento `fused-match-analysis.v1`, com a ressalva `sem_imagem` (F08-05a, #219)."""
    _conferir_perfil(perfil)
    fontes: list[FusionSource] = []
    faltas: list[tuple[interrupcoes.Interrupcao, ...]] = []
    lidos = 0
    for angulo in angulos:
        parcial = None if controle is None else _ControleSomado(controle, lidos)
        luta = _analise_da_luta(angulo.quadros, perfil, angulo.fps_declarado, parcial, angulo.inverter_lados)
        faltas.append(luta.faltas)
        lidos += len(angulo.quadros)
        fontes.append(
            FusionSource(
                camera_id=angulo.video_id,
                label=str(angulo.numero),
                analysis=luta.analise,
                offset_ms=angulo.deslocamento_ms,
                analysis_id=angulo.analise_id,
                video_sha256=angulo.video_sha256,
                sides_swapped=angulo.inverter_lados,
            )
        )
    try:
        fundida = fuse_match(fontes, perfil)
    except ValueError:
        raise ErroAnalise("perfil-invalido") from None
    documento: dict[str, Any] = fused_match_document(fundida, [SEM_IMAGEM])
    for camera, angulo, da_camera in zip(documento["cameras"], angulos, faltas, strict=True):
        camera["frames"] = len(angulo.quadros)
        _com_interrupcoes(camera, da_camera)
    validate(documento, FUSED_MATCH_ANALYSIS_V1)
    return documento


def analisar_treino(
    quadros: Sequence[PoseFrame],
    *,
    fps_declarado: float | None,
    video_sha256: str | None,
    modalidade: str | None,
    trechos_ms: Sequence[tuple[float, float, str]] | None,
    controle: Controle | None = None,
) -> dict[str, Any]:
    """Documento `training-analysis.v1`, com a ressalva `sem_imagem`."""
    if not quadros:
        raise ErroAnalise("sem-quadros")
    lido, faltas = _leitura_com_faltas(quadros, fps_declarado)
    assert lido.fps is not None
    try:
        rastreado = track_training(
            _lotes(quadros),
            Reprodutor(quadros),
            quadros[0].source_id,
            lido.fps,
            cancel=controle,
        )
    except PipelineError as erro:
        raise ErroAnalise(_FALHAS_DO_MOTOR.get(erro.code, "erro-interno")) from None
    if not rastreado.histories:
        raise ErroAnalise("sem-praticantes")
    try:
        trechos = segments_from_ms(rastreado.timestamps_ms, trechos_ms) if trechos_ms else None
        if trechos is not None:
            trechos = [interrupcoes.abrir_trecho(t, faltas) for t in trechos]
        aberto = interrupcoes.abrir_treino(rastreado, faltas)
        analise = analyze_training(aberto.histories, lido.fps, modalidade, trechos, interrupcoes.lados(faltas))
    except ValueError:
        raise ErroAnalise("trechos-invalidos") from None
    documento = training_document(analise, aberto, lido, video_sha256)
    documento["tracking"]["frames"] = len(rastreado)
    _com_interrupcoes(documento, faltas)
    return _sem_imagem(documento, TRAINING_ANALYSIS_V1)
