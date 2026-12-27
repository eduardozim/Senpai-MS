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


# --- strike-evaluation.v2 (#15, #16, #4) ---------------------------------------------

def _evaluation_v2(status="INCONCLUSIVO") -> dict:
    valid = status == "VALIDO"
    return {
        "schema_version": "strike-evaluation.v2",
        "evaluation_id": "ev-2",
        "source_id": "video-1",
        "strike_type": "KOTE",
        "attacker_id": "SHIRO",
        "frames": {"start": 10, "impact": 15, "end": 30},
        "timestamps_ms": {"start": 166.7, "impact": 250.0, "end": 500.0},
        "fps": 60.0,
        "pillars": {"target_impact": 0.9, "fumikomi_sync": None if not valid else 0.8, "posture": 0.7,
                    "zanshin": 0.6, "hasuji": 0.8, "seme": None},
        "unmeasured": {} if valid else {"fumikomi_sync": "sem_pe_observado"},
        "approximated": ["zanshin"],
        "decision": {
            "status": status, "is_valid": valid, "total_score": 0.8 if valid else None, "min_total": 0.74,
            "probability": 0.7 if valid else None, "failed": [], "is_ku_totsu": False, "contact_valid": True, "notes": [],
        },
        "provenance": {"rules_version": "0.2.0", "profile": "normal", "profile_version": 4, "pose_model_sha256": SHA},
    }


@pytest.mark.parametrize("status", ["VALIDO", "INCONCLUSIVO", "INVALIDO"])
def test_strike_evaluation_v2_valid(status):
    s.validate(_evaluation_v2(status))


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d["decision"].update(status="TALVEZ"),
        lambda d: d["decision"].update(is_valid=True),                      # INCONCLUSIVO nunca é válido
        lambda d: d.update(audio={"kiai_detected": True}),                  # áudio simulado não existe (#4)
        lambda d: d["unmeasured"].update(outro="x"),                        # pilar desconhecido
        lambda d: d["pillars"].pop("seme"),                                 # pilares sempre presentes (null = não medido)
        lambda d: d.update(fps=0),
        lambda d: d["provenance"].pop("profile_version"),                   # perfil aprovado e versionado (#17)
    ],
)
def test_strike_evaluation_v2_rejects_invalid(mutate):
    doc = _evaluation_v2()
    mutate(doc)
    with pytest.raises(jsonschema.ValidationError):
        s.validate(doc)


def test_v2_valid_requires_numbers():
    doc = _evaluation_v2("VALIDO")
    doc["decision"]["total_score"] = None
    with pytest.raises(jsonschema.ValidationError):
        s.validate(doc)


def test_v2_status_enum_matches_kendo_rules():
    kr = pytest.importorskip("senpai_kendo_rules")
    enum = s.load_schema(s.STRIKE_EVALUATION_V2)["properties"]["decision"]["properties"]["status"]["enum"]
    assert set(enum) == {kr.VALIDO, kr.INVALIDO, kr.INCONCLUSIVO}


def test_v2_evidence_optional_and_validated():
    doc = _evaluation_v2()
    s.validate(doc)  # sem evidence: continua válido
    doc["evidence"] = {"maai_3d": 0.53, "ku_totsu_threshold": 0.55}
    s.validate(doc)
    doc["evidence"]["ku_totsu_threshold"] = 1.2
    with pytest.raises(jsonschema.ValidationError):
        s.validate(doc)


# --- match-analysis.v1 (#25) ---------------------------------------------------------

def _context() -> dict:
    return {
        "simultaneous": False,
        "peak_wrist_displacement": 0.04,
        "maai_2d": 0.31,
        "ku_totsu_limit_2d": 0.52,
        "kensen_source": "projetado",
        "seme": {"status": "SEME_PRESENTE", "score": 0.8, "reason": None, "displacement": 0.05},
        "counterattack": {"is_counterattack": False, "waza_type": "DIRECT_ATTACK", "reason": None},
        "action": {"rule": "ATTACK", "max_wrist_velocity": 0.05, "suppress": False},
        "camera": {"angle_deg": 72.4, "category": "LATERAL", "method": "par", "reason": None, "feedback": ["ok"]},
        "fumikomi_offset_ms": -33.3,
    }


def _instant(frame: int, fps: float = 30.0) -> dict:
    return {"frame": frame, "timestamp_ms": frame * 1000.0 / fps}


def _match() -> dict:
    return {
        "schema_version": "match-analysis.v1",
        "source_id": "video-1",
        "video": {"sha256": SHA, "width": 1280, "height": 720},
        "read": {
            "status": "COMPLETO", "reason": None, "frames_kept": 300, "frames_consumed": 300,
            "container_frame_count": 300, "frame_step": 1, "fps": 30.0, "fps_source": "instantes",
            "container_fps": 30.0, "variable_fps": False, "first_timestamp_ms": 0.0, "last_timestamp_ms": 9966.7,
        },
        "fps": 30.0,
        "pose_model": {"name": "yolo26n-pose", "weights_sha256": SHA},
        "profile": {"key": "normal", "version": 1, "approved_at": "2026-12-09"},
        "rules_version": "0.3.0",
        "flags": [],
        "tracking": {
            "frames": 300,
            "aka": {"observed": 290, "persisted": 6, "interpolated": 0, "absent": 4},
            "shiro": {"observed": 280, "persisted": 10, "interpolated": 2, "absent": 8},
        },
        "bounds": {
            "status": "PARCIAL",
            "initial": {"start": _instant(0), "end": _instant(30), "score": 0.7, "source": "detected"},
            "final": None,
            "match_start": _instant(33),
            "match_end": _instant(299),
            "measured_frames": 295,
        },
        "strikes": [{"evaluation": _evaluation_v2("VALIDO"), "context": _context()}],
        "undetermined": [{
            "attacker_id": "AKA", "frames": {"start": 90, "impact": 100, "end": 125},
            "timestamps_ms": {"start": 3000.0, "impact": 3333.3, "end": 4166.7},
            "reason": "sem_pulso", "simultaneous": True,
        }],
        "counts": {"VALIDO": 1, "INVALIDO": 0, "INCONCLUSIVO": 0, "INDETERMINADO": 1},
    }


def test_match_analysis_valid():
    doc = _match()
    s.validate(doc)
    doc["strikes"], doc["undetermined"], doc["bounds"]["initial"] = [], [], None
    doc["video"]["sha256"] = None
    doc["flags"] = ["leitura_incompleta", "fps_variavel", "limites_nao_detectados", "sem_imagem"]
    s.validate(doc, s.MATCH_ANALYSIS_V1)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d["strikes"][0]["evaluation"]["decision"].update(status="TALVEZ"),  # v2 validado dentro
        lambda d: d["strikes"][0]["evaluation"].update(strike_type=None),           # indeterminado não é v2
        lambda d: d["strikes"][0]["context"].pop("camera"),
        lambda d: d["strikes"][0]["context"]["camera"].update(confidence_pct=85),    # sem percentuais (C4)
        lambda d: d.update(scoreboard={"aka": 1}),                                   # sem placar (V10)
        lambda d: d["video"].update(name="luta.mp4"),                                # sem nome de arquivo
        lambda d: d["read"].update(status="CANCELADO"),                              # cancelada não gera análise
        lambda d: d["flags"].append("outro"),
        lambda d: d["profile"].update(approved_by="fulano"),                         # aprovador fica na governança
        lambda d: d["undetermined"][0].update(attacker_id="KENSHI_AKA"),
        lambda d: d["counts"].pop("INDETERMINADO"),
        lambda d: d["bounds"].update(status="OUTRO"),
        lambda d: d["tracking"]["aka"].pop("absent"),
    ],
)
def test_match_analysis_rejects_invalid(mutate):
    doc = _match()
    mutate(doc)
    with pytest.raises(jsonschema.ValidationError):
        s.validate(doc)


def test_match_analysis_references_v2_by_id():
    v1 = s.load_schema(s.MATCH_ANALYSIS_V1)
    ref = v1["properties"]["strikes"]["items"]["properties"]["evaluation"]["$ref"]
    assert ref == s.load_schema(s.STRIKE_EVALUATION_V2)["$id"]
    assert {s.load_schema(n)["$id"] for n in s.SCHEMA_FILES} == {
        f"https://senpai.local/schemas/{f}" for f in s.SCHEMA_FILES.values()
    }


# --- training-analysis.v1 ---------------------------------------------------------------------

def _kenshi(kenshi_id: str = "KENSHI_01") -> dict:
    measured = {"value": 82.5, "reason": None}
    missing = {"value": None, "reason": "nenhuma repetição"}
    return {
        "kenshi_id": kenshi_id,
        "observed_frames": 280,
        "presence_s": 9.3,
        "cadence_cpm": 25.8,
        "interval_std_s": 0.21,
        "overall": None,
        "pillars": {
            "movimentacao": {"score": 84.1, "reason": None, "submetrics": {"verticalidade_coluna": measured}},
            "precisao": {"score": None, "reason": "submétrica obrigatória sem medida: trajetoria_alvo",
                         "submetrics": {"trajetoria_alvo": missing}},
            "constancia": {"score": 77.0, "reason": None, "submetrics": {}},
        },
        "repetitions": [{
            **_instant(100), "strike_type": None, "type_reason": "sem_pulso", "center": None, "target": None,
            "posture": 91.2, "furikaburi": 100.0, "kikentai_ms": -33.3, "kikentai": 100.0,
        }],
    }


def _training() -> dict:
    return {
        "schema_version": "training-analysis.v1",
        "source_id": "video-2",
        "video": {"sha256": SHA, "width": 1280, "height": 720},
        "read": _match()["read"],
        "fps": 30.0,
        "pose_model": {"name": "yolo26n-pose", "weights_sha256": SHA},
        "pillar_rules": {"source": "legado v0.4.2.0", "calibrated": False},
        "flags": [],
        "modality": {"key": "kirikaeshi", "source": "MANUAL"},
        "suggestion": {"method": "regra_fixa_legado", "calibrated": False, "has_sonkyo": False,
                       "segments": [{"start": _instant(0), "last": _instant(299), "modality_key": "suburi"}]},
        "tracking": {
            "frames": 300,
            "kenshis": [{"kenshi_id": "KENSHI_01", "first": _instant(0), "last": _instant(299),
                         "observed_frames": 280, "reassociations": 1, "left_scene": False}],
            "reassociations": [{"kenshi_id": "KENSHI_01", "at": _instant(150), "gap_ms": 400.0, "distance": 0.05}],
            "merge_suggestions": [{"earlier_id": "KENSHI_01", "later_id": "KENSHI_02", "appearance_score": 0.91,
                                   "gap_ms": 5000.0, "calibrated": False}],
            "unpositioned_candidates": 0,
        },
        "kenshis": [_kenshi()],
        "segments": [{"index": 0, "start": _instant(0), "last": _instant(299), "modality_key": "kirikaeshi",
                      "source": "MANUAL", "kenshis": [_kenshi()]}],
        "blocks": [{"modality_key": "kirikaeshi", "segment_indexes": [0], "frames": 300, "kenshis": [_kenshi()]}],
    }


def test_training_analysis_valid():
    doc = _training()
    s.validate(doc)
    doc["modality"] = {"key": None, "source": "NAO_INFORMADA"}
    doc["segments"][0].update(modality_key=None, source="NAO_INFORMADA")
    doc["blocks"], doc["video"]["sha256"] = [], None
    doc["flags"] = ["leitura_incompleta", "fps_variavel", "modalidade_nao_informada", "sem_imagem"]
    s.validate(doc, s.TRAINING_ANALYSIS_V1)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d["kenshis"][0]["repetitions"][0].update(status="VALIDO"),          # sem veredito (G1)
        lambda d: d["kenshis"][0]["repetitions"][0].update(total_score=85.0),         # G1
        lambda d: d["suggestion"].update(confidence=0.92),                            # sem confiança (G3)
        lambda d: d["suggestion"].update(calibrated=True),
        lambda d: d["pillar_rules"].update(calibrated=True),                          # heurística não calibrada
        lambda d: d["modality"].update(key="karate"),
        lambda d: d["modality"].update(source="MODELO"),                              # sem classificador (G4)
        lambda d: d["kenshis"][0]["pillars"]["movimentacao"].update(score=120.0),     # G5
        lambda d: d["kenshis"][0]["pillars"]["precisao"]["submetrics"]["trajetoria_alvo"].pop("reason"),
        lambda d: d["kenshis"][0].update(name="Fulano"),                              # sem nomes de pessoas
        lambda d: d["tracking"]["kenshis"][0].update(thumbnail="..."),                # sem imagens (T6)
        lambda d: d["tracking"]["merge_suggestions"][0].update(calibrated=True),     # T2
        lambda d: d["kenshis"][0].update(kenshi_id="Aluno 1"),
        lambda d: d["video"].update(name="treino.mp4"),                               # sem nome de arquivo
        lambda d: d["read"].update(status="CANCELADO"),                               # bloco do match-analysis.v1
        lambda d: d.update(scoreboard={}),
        lambda d: d.update(segments=[]),
        lambda d: d["flags"].append("outro"),
    ],
)
def test_training_analysis_rejects_invalid(mutate):
    doc = _training()
    mutate(doc)
    with pytest.raises(jsonschema.ValidationError):
        s.validate(doc)


def test_training_analysis_reuses_match_blocks_by_id():
    t = s.load_schema(s.TRAINING_ANALYSIS_V1)
    base = s.load_schema(s.MATCH_ANALYSIS_V1)["$id"]
    for name in ("video", "read", "pose_model"):
        assert t["properties"][name]["$ref"] == f"{base}#/properties/{name}"


def test_training_modality_keys_are_the_14_modalities():
    keys = s.load_schema(s.TRAINING_ANALYSIS_V1)["$defs"]["modality_key"]["enum"]
    assert len(keys) == len(set(keys)) == 14


def _diagnosis() -> dict:
    return {
        "findings": [{
            "metric": "resistencia_fadiga", "label": "Resistência à fadiga", "pillar": "constancia", "value": 60.0,
            "reference": 75.0, "severity": "prioritaria", "what": "A postura cai no fim da sessão.",
            "where": "A queda aparece a partir de 00:05.",
            "moments": [{"at": _instant(150), "value": None, "detail": "início do último terço"}],
            "why": "A técnica precisa se manter até o último golpe.", "causes": ["Condicionamento físico"],
        }],
        "strengths": [{"metric": "verticalidade_coluna", "label": "Verticalidade da coluna (Shisei)", "value": 82.5,
                       "reference": 80.0, "text": "Coluna ereta e estável."}],
        "unmeasured": [{"metric": "trajetoria_alvo", "label": "Trajetória no alvo (Datotsu-bui)",
                        "reason": "nenhuma repetição"}],
        "exercises": [{"id": "haya_suburi", "kind": "corretivo", "reason": "Corrige: Resistência à fadiga (60%)",
                       "severity": "prioritaria", "dose": "3 séries de 30", "format": "solo",
                       "level": "intermediario", "target": "Resistência à fadiga"}],
        "exercises_reason": None,
        "plan": ["Aquecimento (5 min)."],
        "goals": [{"metric": "resistencia_fadiga", "label": "Resistência à fadiga", "current": 60.0, "target": 70.0,
                   "text": "Resistência à fadiga: de 60% para 70% ou mais"}],
        "repetitions_analyzed": 1,
    }


def _training_with_diagnosis() -> dict:
    doc = _training()
    doc["diagnosis_rules"] = {"source": "legado v0.4.2.0", "calibrated": False, "language": "pt-BR",
                              "catalog": {"version": 1, "sha256": SHA, "reviewed": False}}
    doc["kenshis"][0]["diagnosis"] = _diagnosis()
    doc["blocks"][0]["kenshis"][0]["diagnosis"] = _diagnosis()
    return doc


def test_training_analysis_with_diagnosis_valid():
    doc = _training_with_diagnosis()
    s.validate(doc)
    d = doc["kenshis"][0]["diagnosis"]
    d.update(exercises=[], plan=[], exercises_reason="modalidade não informada", findings=[], strengths=[])
    s.validate(doc, s.TRAINING_ANALYSIS_V1)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d["diagnosis_rules"].update(calibrated=True),                       # heurística (D6)
        lambda d: d["diagnosis_rules"].update(language="en"),
        lambda d: d["diagnosis_rules"]["catalog"].update(sha256="xyz"),
        lambda d: d["diagnosis_rules"]["catalog"].pop("reviewed"),                    # revisão explícita
        lambda d: d["diagnosis_rules"]["catalog"].update(version=0),
        lambda d: d["kenshis"][0]["diagnosis"]["findings"][0].update(metric="forma"),
        lambda d: d["kenshis"][0]["diagnosis"]["findings"][0].update(severity="grave"),
        lambda d: d["kenshis"][0]["diagnosis"]["findings"][0].update(value=None),     # só o que foi medido (D1)
        lambda d: d["kenshis"][0]["diagnosis"]["findings"][0].update(value=120.0),
        lambda d: d["kenshis"][0]["diagnosis"]["findings"][0]["moments"][0].update(tempo_s=5.0),
        lambda d: d["kenshis"][0]["diagnosis"]["findings"][0]["moments"].extend([{}] * 3),
        lambda d: d["kenshis"][0]["diagnosis"]["exercises"][0].update(kind="outro"),
        lambda d: d["kenshis"][0]["diagnosis"]["exercises"][0].update(format="online"),
        lambda d: d["kenshis"][0]["diagnosis"]["exercises"][0].update(passos=["..."]),  # texto fica no catálogo
        lambda d: d["kenshis"][0]["diagnosis"]["unmeasured"][0].update(reason=""),
        lambda d: d["kenshis"][0]["diagnosis"].pop("exercises_reason"),
        lambda d: d["kenshis"][0]["diagnosis"].update(narrative="..."),                # narrativa: F07
        lambda d: d["kenshis"][0]["diagnosis"].update(kinesthetic={}),                  # perfil cinestésico: F09
    ],
)
def test_training_diagnosis_rejects_invalid(mutate):
    doc = _training_with_diagnosis()
    mutate(doc)
    with pytest.raises(jsonschema.ValidationError):
        s.validate(doc)


def test_training_diagnosis_metrics_are_the_ten_submetrics():
    t = s.load_schema(s.TRAINING_ANALYSIS_V1)
    assert len(set(t["$defs"]["metric"]["enum"])) == 10


def _fused() -> dict:
    pillars = {"target_impact": 0.9, "fumikomi_sync": None, "posture": 0.8, "zanshin": 0.7}
    measurement = {"value": 0.9, "reason": None, "approximation": False}
    camera = {
        "camera_id": "v1", "status": "VALIDO", "reason": None, "window": [10, 30], "observed_frames": 21,
        "impact_frame": 20, "impact_ms": 666.0, "peak_velocity": 0.05, "velocity_threshold": 0.025,
        "technique": "MEN", "technique_reason": None, "technique_matches": True,
        "pillars": {"target_impact": measurement, "fumikomi_sync": None, "posture": measurement, "zanshin": measurement},
        "evaluation": {"status": "VALIDO", "failed": [], "total_score": 0.8, "unmeasured": [], "strike_type": "MEN"},
        "pillars_valid": True,
    }
    candidate = {"camera_id": "v1", "attacker_id": "AKA", "strike_type": "MEN", "frame": 20, "time_ms": 666.0,
                 "within_bounds": True}
    return {
        "schema_version": "fused-match-analysis.v1",
        "profile": {"key": "normal", "version": 1, "approved_at": "2026-12-09"},
        "rules_version": "0.1.0",
        "flags": ["sem_imagem"],
        "fusion": {"profile_name": "normal", "window_ms": 333.0, "cooldown_ms": 666.0, "velocity_threshold": 0.025},
        "cameras": [
            {"camera_id": f"v{i}", "label": str(i), "analysis_id": f"a{i}", "video_sha256": SHA, "fps": 30.0,
             "offset_ms": 0.0, "frames": 300, "sides_swapped": False}
            for i in (1, 2)
        ],
        "strikes": [{
            "status": "VALIDO", "reason": None, "impact_ms": 666.0, "attacker_id": "AKA",
            "reference_technique": "MEN", "technique": "MEN", "technique_reason": None,
            "trigger": candidate, "absorbed": [{**candidate, "camera_id": "v2"}],
            "num_cameras": 2, "required_quorum": 2, "valid_cameras": 2, "inconclusive_cameras": 0,
            "pillars": pillars, "fumikomi_offset_ms": None, "joint_evaluation": None, "joint_score": 0.8,
            "pillars_valid": False, "cameras": [camera, {**camera, "camera_id": "v2"}],
        }],
        "counts": {"VALIDO": 1, "INVALIDO": 0, "INCONCLUSIVO": 0},
    }


def test_fused_match_analysis_v1_accepts_valid_and_rejects_ippon_and_one_camera():
    s.validate(_fused())
    with_ippon = copy.deepcopy(_fused())
    with_ippon["strikes"][0]["is_ippon"] = True
    with pytest.raises(jsonschema.ValidationError):
        s.validate(with_ippon)
    one_camera = copy.deepcopy(_fused())
    one_camera["cameras"] = one_camera["cameras"][:1]
    with pytest.raises(jsonschema.ValidationError):
        s.validate(one_camera)
    other_flag = copy.deepcopy(_fused())
    other_flag["flags"] = ["leitura_incompleta"]
    with pytest.raises(jsonschema.ValidationError):
        s.validate(other_flag)


# --- interruptions (#252) ------------------------------------------------------------

@pytest.mark.parametrize("make, target", [(_match, lambda d: d), (_fused, lambda d: d["cameras"][0]),
                                          (_training, lambda d: d)])
def test_interruptions_are_optional_and_validated(make, target):
    doc = make()
    target(doc)["interruptions"] = [{"start_ms": 0, "end_ms": 1500.5}]
    s.validate(doc)
    for invalid in ([], [{"start_ms": 1}], [{"start_ms": -1, "end_ms": 2}], [{"start_ms": 1, "end_ms": 2, "x": 0}]):
        target(doc)["interruptions"] = invalid
        with pytest.raises(jsonschema.ValidationError):
            s.validate(doc)
