"""Contratos versionados do SenpAI.

Fonte da verdade: os arquivos JSON Schema em ``senpai_schemas/json``. Os tipos Python
abaixo espelham ``pose.v1`` para uso pelos serviços; ``validate`` confere qualquer
documento contra o schema (requer o extra ``validate``). Um schema pode referenciar outro
pelo ``$id`` (``match-analysis.v1`` contém documentos ``strike-evaluation.v2``;
``training-analysis.v1`` reaproveita blocos do ``match-analysis.v1``). ``fused-match-analysis.v1`` é a análise
fundida das câmeras de uma luta (F08-05a, #219).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import cache
from importlib import resources
from typing import Any

POSE_V1 = "pose.v1"
STRIKE_EVALUATION_V1 = "strike-evaluation.v1"
STRIKE_EVALUATION_V2 = "strike-evaluation.v2"
MATCH_ANALYSIS_V1 = "match-analysis.v1"
TRAINING_ANALYSIS_V1 = "training-analysis.v1"
FUSED_MATCH_ANALYSIS_V1 = "fused-match-analysis.v1"
SCHEMA_FILES = {
    POSE_V1: "pose.v1.schema.json",
    STRIKE_EVALUATION_V1: "strike-evaluation.v1.schema.json",
    STRIKE_EVALUATION_V2: "strike-evaluation.v2.schema.json",
    MATCH_ANALYSIS_V1: "match-analysis.v1.schema.json",
    TRAINING_ANALYSIS_V1: "training-analysis.v1.schema.json",
    FUSED_MATCH_ANALYSIS_V1: "fused-match-analysis.v1.schema.json",
}

# Ordem oficial COCO-17 (mesma de legacy/streamlit/src/vision/pose_detector.py:31-49).
COCO17_KEYPOINTS: tuple[str, ...] = (
    "NOSE", "LEFT_EYE", "RIGHT_EYE", "LEFT_EAR", "RIGHT_EAR",
    "LEFT_SHOULDER", "RIGHT_SHOULDER", "LEFT_ELBOW", "RIGHT_ELBOW",
    "LEFT_WRIST", "RIGHT_WRIST", "LEFT_HIP", "RIGHT_HIP",
    "LEFT_KNEE", "RIGHT_KNEE", "LEFT_ANKLE", "RIGHT_ANKLE",
)


@cache
def load_schema(name: str) -> dict[str, Any]:
    """Carrega o JSON Schema de um contrato (ex.: ``"pose.v1"``)."""
    filename = SCHEMA_FILES[name]
    text = resources.files(__package__).joinpath("json", filename).read_text(encoding="utf-8")
    return json.loads(text)


def validate(document: dict[str, Any], name: str | None = None) -> None:
    """Valida ``document`` contra o schema indicado (ou o de ``schema_version``).

    Lança ``jsonschema.ValidationError`` se inválido.
    """
    import jsonschema
    from referencing import Registry, Resource

    schema = load_schema(name or document["schema_version"])
    registry = Registry().with_resources(
        (load_schema(n)["$id"], Resource.from_contents(load_schema(n))) for n in SCHEMA_FILES
    )
    jsonschema.Draft202012Validator(schema, registry=registry).validate(document)


@dataclass(frozen=True)
class Keypoint:
    name: str
    x: float
    y: float
    conf: float

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "x": self.x, "y": self.y, "conf": self.conf}


@dataclass(frozen=True)
class Person:
    person_index: int
    score: float
    bbox: tuple[float, float, float, float]
    keypoints: tuple[Keypoint, ...]

    def keypoint(self, name: str) -> Keypoint:
        return self.keypoints[COCO17_KEYPOINTS.index(name)]

    def to_dict(self) -> dict[str, Any]:
        return {
            "person_index": self.person_index,
            "score": self.score,
            "bbox": list(self.bbox),
            "keypoints": [k.to_dict() for k in self.keypoints],
        }


@dataclass(frozen=True)
class ModelInfo:
    name: str
    weights_sha256: str
    runtime: str
    precision: str
    params: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "weights_sha256": self.weights_sha256,
            "runtime": self.runtime,
            "precision": self.precision,
            "params": dict(self.params),
        }


@dataclass(frozen=True)
class PoseFrame:
    source_id: str
    frame_index: int
    timestamp_ms: float
    width: int
    height: int
    model: ModelInfo
    persons: tuple[Person, ...]
    schema_version: str = POSE_V1

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "source_id": self.source_id,
            "frame_index": self.frame_index,
            "timestamp_ms": self.timestamp_ms,
            "image": {"width": self.width, "height": self.height},
            "model": self.model.to_dict(),
            "persons": [p.to_dict() for p in self.persons],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PoseFrame:
        if data.get("schema_version") != POSE_V1:
            raise ValueError(f"schema_version inesperada: {data.get('schema_version')!r}")
        m = data["model"]
        return cls(
            source_id=data["source_id"],
            frame_index=data["frame_index"],
            timestamp_ms=data["timestamp_ms"],
            width=data["image"]["width"],
            height=data["image"]["height"],
            model=ModelInfo(m["name"], m["weights_sha256"], m["runtime"], m["precision"], dict(m["params"])),
            persons=tuple(
                Person(
                    person_index=p["person_index"],
                    score=p["score"],
                    bbox=tuple(p["bbox"]),
                    keypoints=tuple(Keypoint(k["name"], k["x"], k["y"], k["conf"]) for k in p["keypoints"]),
                )
                for p in data["persons"]
            ),
        )


__all__ = [
    "COCO17_KEYPOINTS",
    "FUSED_MATCH_ANALYSIS_V1",
    "MATCH_ANALYSIS_V1",
    "POSE_V1",
    "SCHEMA_FILES",
    "STRIKE_EVALUATION_V1",
    "STRIKE_EVALUATION_V2",
    "TRAINING_ANALYSIS_V1",
    "Keypoint",
    "ModelInfo",
    "Person",
    "PoseFrame",
    "load_schema",
    "validate",
]
