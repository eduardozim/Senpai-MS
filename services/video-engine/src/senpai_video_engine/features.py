"""Envelope versionado para guardar features de um vídeo (achados V7, V8).

O legado guarda poses e rastreamento em ``data/feature_cache/*.pkl.gz`` (pickle) e, no modo
treino, em ``annotated_tracks_cache.pkl`` na pasta corrente. Aqui não há gravação em disco: a
retenção e o armazenamento (MinIO/S3, PostgreSQL) são decididos na F05. Este módulo só define
como as features viram bytes e voltam, para a F05 apenas escolher onde guardar.

- **Sem pickle:** JSON comprimido com gzip. Ler um arquivo adulterado nunca executa código.
- **Chave forte:** SHA-256 do arquivo inteiro (o legado usa o tamanho e o SHA-1 do primeiro e do
  último MB), SHA-256 dos pesos do modelo (o legado usa o nome), parâmetros e versão do código.
- **Privacidade:** o envelope recusa chaves que identifiquem o arquivo (caminho, nome).
"""

from __future__ import annotations

import gzip
import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from .cancel import CancelToken
from .source import PathLike, local_path

ENVELOPE_VERSION = "feature-envelope.v1"
CHUNK_BYTES = 1 << 20
FORBIDDEN_KEYS = frozenset({"video_path", "video_name", "path", "filename", "file_name", "source_path"})
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class FeatureError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def file_sha256(source: PathLike, cancel: CancelToken | None = None) -> str:
    """SHA-256 do arquivo inteiro, lido em blocos de 1 MB (cancelável entre blocos)."""
    digest = hashlib.sha256()
    with open(local_path(source), "rb") as fh:
        while True:
            if cancel is not None:
                cancel.raise_if_cancelled(0)
            block = fh.read(CHUNK_BYTES)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


@dataclass(frozen=True)
class FeatureKey:
    video_sha256: str
    model_sha256: str
    code_version: str
    params: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name in ("video_sha256", "model_sha256"):
            if not _SHA256.match(getattr(self, name)):
                raise ValueError(f"{name} deve ser um SHA-256 em hexadecimal minúsculo")
        if not self.code_version:
            raise ValueError("code_version é obrigatório")

    def as_dict(self) -> dict[str, Any]:
        return {
            "video_sha256": self.video_sha256,
            "model_sha256": self.model_sha256,
            "code_version": self.code_version,
            "params": dict(self.params),
        }

    def digest(self) -> str:
        canonical = json.dumps(self.as_dict(), sort_keys=True, separators=(",", ":"), allow_nan=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _check_private(value: Any) -> None:
    if isinstance(value, Mapping):
        for k, v in value.items():
            if str(k).lower() in FORBIDDEN_KEYS:
                raise FeatureError("chave_identifica_arquivo")
            _check_private(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            _check_private(v)


def encode(key: FeatureKey, payload: Mapping[str, Any]) -> bytes:
    """Envelope determinístico (mesma entrada, mesmos bytes): JSON ordenado + gzip sem data."""
    _check_private(payload)
    _check_private(key.params)
    doc = {"envelope": ENVELOPE_VERSION, "key": key.as_dict(), "key_digest": key.digest(), "payload": payload}
    try:
        raw = json.dumps(doc, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=False)
    except (TypeError, ValueError) as exc:
        raise FeatureError("payload_nao_serializavel") from exc
    return gzip.compress(raw.encode("utf-8"), compresslevel=6, mtime=0)


def decode(data: bytes, expected: FeatureKey) -> dict[str, Any]:
    """Abre o envelope e confere versão e chave. Envelope de outra chave é recusado."""
    try:
        doc = json.loads(gzip.decompress(data).decode("utf-8"))
    except (OSError, EOFError, UnicodeDecodeError, ValueError) as exc:
        raise FeatureError("envelope_ilegivel") from exc
    if not isinstance(doc, dict) or doc.get("envelope") != ENVELOPE_VERSION:
        raise FeatureError("versao_desconhecida")
    if doc.get("key_digest") != expected.digest():
        raise FeatureError("chave_diferente")
    payload = doc.get("payload")
    if not isinstance(payload, dict):
        raise FeatureError("payload_invalido")
    return payload
