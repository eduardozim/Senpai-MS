from __future__ import annotations

import copy

import jsonschema
import pytest

import senpai_schemas as s

SHA = "eb3bb8268828aeaf515cec23a4bfafd793944a86fe9af94ba7823609c14522a9"


def _frame(n_persons: int = 1) -> s.PoseFrame:
    kps = tuple(s.Keypoint(name, 0.1 + i * 0.01, 0.2 + i * 0.02, 0.9) for i, name in enumerate(s.COCO17_KEYPOINTS))
    persons = tuple(s.Person(i, 0.8, (0.1, 0.1, 0.5, 0.9), kps) for i in range(n_persons))
    model = s.ModelInfo("yolo26n-pose", SHA, "cuda", "fp16", {"conf": 0.25, "imgsz": 640})
    return s.PoseFrame("video-1", 3, 100.0, 1280, 720, model, persons)


def _evaluation() -> dict:
    return {
        "schema_version": "strike-evaluation.v1",
        "evaluation_id": "ev-1",
        "source_id": "video-1",
        "strike_type": "MEN",
        "attacker_id": "AKA",
        "frames": {"start": 10, "impact": 15, "end": 30},
        "timestamps_ms": {"start": 333.3, "impact": 500.0, "end": 1000.0},
        "pillars": {"target_impact": 0.9, "fumikomi_sync": 0.8, "posture": 0.7, "zanshin": 0.6, "hasuji": None, "seme": 0.7},
        "defaulted": ["seme"],
        "decision": {
            "is_valid": True, "total_score": 0.8, "min_total": 0.74, "probability": 0.7,
            "failed": [], "is_ku_totsu": False, "contact_valid": True,
        },
        "provenance": {"rules_version": "0.1.0", "profile": "normal", "pose_model_sha256": SHA},
    }


def test_coco17_has_17_unique_names_matching_schema_enum():
    enum = s.load_schema(s.POSE_V1)["$defs"]["keypoint"]["properties"]["name"]["enum"]
    assert list(s.COCO17_KEYPOINTS) == enum
    assert len(set(s.COCO17_KEYPOINTS)) == 17


@pytest.mark.parametrize("n", [0, 1, 2])
def test_pose_frame_roundtrip_and_valid(n):
    frame = _frame(n)
    doc = frame.to_dict()
    s.validate(doc)
    assert s.PoseFrame.from_dict(doc) == frame


def test_person_keypoint_lookup():
    assert _frame().persons[0].keypoint("RIGHT_HIP").name == "RIGHT_HIP"


def test_pose_frame_rejects_wrong_version():
    doc = _frame().to_dict()
    doc["schema_version"] = "pose.v0"
    with pytest.raises(ValueError):
        s.PoseFrame.from_dict(doc)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d["persons"][0]["keypoints"].pop(),                       # 16 keypoints
        lambda d: d["persons"][0]["keypoints"][0].update(conf=1.5),         # conf fora de [0,1]
        lambda d: d["persons"][0]["keypoints"][0].update(name="LEFT_FOOT"),  # nome fora do COCO-17
        lambda d: d["model"].update(weights_sha256="abc"),                 # hash inválido
        lambda d: d["model"].update(runtime="tpu"),                        # runtime desconhecido
        lambda d: d.update(extra=1),                                       # campo não previsto
        lambda d: d.pop("timestamp_ms"),                                   # campo obrigatório
    ],
)
def test_pose_schema_rejects_invalid(mutate):
    doc = _frame().to_dict()
    mutate(doc)
    with pytest.raises(jsonschema.ValidationError):
        s.validate(doc, s.POSE_V1)


def test_strike_evaluation_valid():
    s.validate(_evaluation())


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.update(strike_type="NUKI"),
        lambda d: d["pillars"].update(posture=1.2),
        lambda d: d["defaulted"].append("seme"),
        lambda d: d["decision"]["failed"].append("OUTRO"),
        lambda d: d["provenance"].pop("pose_model_sha256"),
    ],
)
def test_strike_evaluation_rejects_invalid(mutate):
    doc = copy.deepcopy(_evaluation())
    mutate(doc)
    with pytest.raises(jsonschema.ValidationError):
        s.validate(doc)


def test_failure_codes_match_kendo_rules():
    kr = pytest.importorskip("senpai_kendo_rules")
    enum = s.load_schema(s.STRIKE_EVALUATION_V1)["properties"]["decision"]["properties"]["failed"]["items"]["enum"]
    assert set(enum) == set(kr.FAILURE_CODES.values()) | {"KU_TOTSU_VAZIO"}
