"""Configuração de vídeos e keypoints, lida das variáveis de ambiente (F06-05, #112; decisões R4, R6 e R7).

- `SENPAI_OBJETOS_DIR`: pasta do armazenamento, fora do repositório. Sem ela, as rotas de sessões, vídeos e
  keypoints respondem 503 (`armazenamento-nao-configurado`).
- `SENPAI_VIDEO_MAX_BYTES`: tamanho máximo de um vídeo; padrão de 1 GiB.
- `SENPAI_POSE_MAX_BYTES`: tamanho máximo do corpo do envio de keypoints; padrão de 200 MiB.
- `SENPAI_POSE_PESOS_SHA256`: SHA-256 dos pesos aprovados do modelo de pose, separados por vírgula. Sem ela, o
  envio de keypoints responde 503 (`pose-nao-configurada`).

Valores inválidos impedem a API de subir; a mensagem cita a variável, não o valor.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

OBJETOS_DIR_ENV = "SENPAI_OBJETOS_DIR"
VIDEO_MAX_ENV = "SENPAI_VIDEO_MAX_BYTES"
POSE_MAX_ENV = "SENPAI_POSE_MAX_BYTES"
POSE_PESOS_ENV = "SENPAI_POSE_PESOS_SHA256"

MIB = 1024 * 1024
VIDEO_MAX_PADRAO = 1024 * MIB
POSE_MAX_PADRAO = 200 * MIB
_SHA256 = re.compile(r"[0-9a-f]{64}")


class ConfigMidiaError(ValueError):
    pass


@dataclass(frozen=True)
class ConfigMidia:
    objetos_dir: Path
    video_max_bytes: int = VIDEO_MAX_PADRAO
    pose_max_bytes: int = POSE_MAX_PADRAO
    pesos: frozenset[str] = frozenset()


def _inteiro(source: Mapping[str, str], nome: str, padrao: int, minimo: int, maximo: int) -> int:
    texto = source.get(nome, "").strip()
    if not texto:
        return padrao
    try:
        valor = int(texto)
    except ValueError:
        raise ConfigMidiaError(f"{nome} precisa ser um número inteiro") from None
    if not minimo <= valor <= maximo:
        raise ConfigMidiaError(f"{nome} precisa ficar entre {minimo} e {maximo}")
    return valor


def carregar(source: Mapping[str, str]) -> ConfigMidia | None:
    pasta = source.get(OBJETOS_DIR_ENV, "").strip()
    if not pasta:
        return None
    pesos = frozenset(p.strip().lower() for p in source.get(POSE_PESOS_ENV, "").split(",") if p.strip())
    if any(not _SHA256.fullmatch(p) for p in pesos):
        raise ConfigMidiaError(f"{POSE_PESOS_ENV} precisa ter SHA-256 em hexadecimal, separados por vírgula")
    return ConfigMidia(
        objetos_dir=Path(pasta),
        video_max_bytes=_inteiro(source, VIDEO_MAX_ENV, VIDEO_MAX_PADRAO, 1, 16 * 1024 * MIB),
        pose_max_bytes=_inteiro(source, POSE_MAX_ENV, POSE_MAX_PADRAO, 1, 4 * 1024 * MIB),
        pesos=pesos,
    )
