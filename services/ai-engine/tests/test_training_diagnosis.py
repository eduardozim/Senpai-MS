"""Diagnóstico pedagógico do modo treino (#25): legado idêntico, modo explícito e documento."""

from __future__ import annotations

import copy
import json
import random
from dataclasses import replace
from types import SimpleNamespace

import pytest

pytest.importorskip("numpy")
pytest.importorskip("cv2")
pytest.importorskip("scipy")

import senpai_schemas as schemas
from conftest import LEGACY_ROOT
from test_training import (  # noqa: F401
    LEGACY_FPS,
    FakeEstimator,
    _batches,
    _scene_for_video,
    _strike,
    legacy_training,
    pose_frames,
    same,
)
from training_scene import random_scene

from senpai_ai_engine.training import (
    MODALITIES,
    analyze_training,
    analyze_training_legacy,
    catalog_from_document,
    diagnose,
    kenshi_training,
    load_catalog,
    track_training,
    training_document,
)
from senpai_ai_engine.training import diagnosis as td

CATALOG = load_catalog()
LEGACY_CATALOG = LEGACY_ROOT / "config" / "exercise_catalog.json"
GROUPS = ("movimentacao_submetrics", "precisao_submetrics", "constancia_submetrics")


# --- Catálogo -----------------------------------------------------------------------------------

def test_bundled_catalog_is_the_legacy_catalog():
    legacy = json.loads(LEGACY_CATALOG.read_text(encoding="utf-8"))
    assert [dict(e) for e in CATALOG.exercises] == legacy["exercicios"]
    assert CATALOG.version == 1 and CATALOG.reviewed is False and len(CATALOG.exercises) == 19
    assert CATALOG.sha256 == td.catalog_sha256(legacy)
    # O SHA-256 é do conteúdo canônico: não muda com o fim de linha nem com a indentação.
    assert td.catalog_sha256(json.loads(json.dumps(legacy, indent=4))) == CATALOG.sha256


def test_catalog_from_document_validates_like_the_legacy_save():
    ok = {"id": "a", "nome": "A", "formato": "solo", "corrige": ["regularidade_ritmo"],
          "dose": {"leve": "1", "moderada": "2", "prioritaria": "3"}}
    cat = catalog_from_document({"versao": 2, "revisado": True, "exercicios": [ok]})
    assert (cat.version, cat.reviewed, len(cat.exercises)) == (2, True, 1)
    assert catalog_from_document({}).exercises == ()
    with pytest.raises(ValueError, match="Identificadores repetidos: a"):
        catalog_from_document({"exercicios": [ok, ok]})
    with pytest.raises(ValueError, match="A: Formato inválido"):
        catalog_from_document({"exercicios": [{**ok, "formato": "online"}]})


def _random_exercise(rng, i):
    metrics = list(td.METRICS) + ["forma"]
    ex = {"id": rng.choice([f"ex{i}", "", " "]), "nome": rng.choice([f"Exercício {i}", ""]),
          "formato": rng.choice(list(td.FORMATS) + ["online", None])}
    if rng.random() < 0.7:
        ex["nivel"] = rng.choice(list(td.LEVELS) + ["mestre"])
    for field in ("corrige", "reforca"):
        if rng.random() < 0.6:
            ex[field] = rng.sample(metrics, rng.randint(0, 3))
    if rng.random() < 0.3:
        ex["modalidades"] = rng.sample(list(MODALITIES), rng.randint(1, 3))
    if rng.random() < 0.2:
        ex["manutencao"] = True
    if rng.random() < 0.9:
        ex["dose"] = {s: rng.choice([f"{s}: 3 séries no ritmo alvo", f"dose {s}", "", " "])
                      for s in td.SEVERITIES if rng.random() < 0.9}
    for field in ("passos", "pontos_de_atencao", "erros_comuns"):
        if rng.random() < 0.5:
            ex[field] = [f"{field} {j}" for j in range(rng.randint(0, 3))]
    if rng.random() < 0.5:
        ex["como_medir"] = "contar"
    return ex


@pytest.mark.legacy
def test_catalog_helpers_match_legacy(legacy_training):  # noqa: F811 - fixture do pytest
    ltf = legacy_training.ltf
    rng = random.Random(7)
    for i in range(400):
        ex = _random_exercise(rng, i)
        assert td.validate_exercise(ex) == ltf.validate_exercise(ex)
    exercises = [_random_exercise(rng, i) for i in range(30)] + [dict(e) for e in CATALOG.exercises]
    assert td.catalog_coverage(exercises) == ltf.catalog_coverage(exercises)
    for text in ("Kirikaeshi Ō-waza", "  ", "Sayū-men 2x", "ção"):
        assert td.slugify(text) == ltf.slugify(text)
    for sec in (None, -3.0, 0.0, 59.99, 61.5, 3725.0):
        assert td.fmt_time(sec) == ltf.fmt_time(sec)


# --- Composição idêntica ao legado --------------------------------------------------------------

def _random_pillars(rng):
    groups = {g: {} for g in GROUPS}
    for key, spec in td.METRICS.items():
        if rng.random() < 0.85:
            ref = spec["ref"]
            value = rng.choice([rng.uniform(0, 100), ref, ref - 7.0, ref - 15.0, ref - 6.9, ref - 14.9, 100.0, 0.0])
            groups[f"{spec['pilar']}_submetrics"][key] = round(value, 1)
    if rng.random() < 0.1:
        groups["precisao_submetrics"]["kikentai_sincronismo"] = None   # não numérico: ignorado
    if rng.random() < 0.1:
        groups["movimentacao_submetrics"]["forma"] = 50.0             # métrica fora da tabela: ignorada
    reps, t = [], rng.uniform(0, 5)
    for i in range(rng.choice([0, 1, 2, 3, 4, 6, 9, 12])):
        t += rng.choice([0.5, 1.0, 1.0, 1.0, 2.5, rng.uniform(0.2, 4.0)])
        rep = {"rep": i + 1, "tempo_s": round(t, 2) if rng.random() < 0.95 else None}
        for key in ("centro", "alvo", "postura", "furikaburi"):
            if rng.random() < 0.8:
                rep[key] = round(rng.uniform(20, 100), 1)
        if rng.random() < 0.6:
            rep["kikentai_ms"] = round(rng.choice([rng.uniform(-200, 250), 0.0, 31.0, -31.0]), 1)
            rep["kikentai"] = round(rng.uniform(0, 100), 1)
        reps.append(rep)
    pillars = {**groups, "rep_details": reps}
    if rng.random() < 0.9:
        pillars["cadence_cpm"] = round(rng.uniform(0, 120), 1)
    if rng.random() < 0.3:
        pillars["nao_medidos"] = [{"metrica": "kikentai_sincronismo", "label": "Sincronismo Ki-Ken-Tai-Ichi",
                                   "motivo": "nenhum golpe detectado"}]
    return pillars


@pytest.mark.legacy
def test_build_diagnosis_matches_legacy(legacy_training):  # noqa: F811 - fixture do pytest
    """Pilares, repetições, modalidades e catálogos aleatórios: diagnóstico e listas idênticos."""
    L = legacy_training
    rng = random.Random(25)
    kinds = set()
    for case in range(600):
        pillars = _random_pillars(rng)
        key = rng.choice(list(MODALITIES) + [None, "xadrez"])
        if case % 3 == 0:
            catalog = [dict(e) for e in CATALOG.exercises]
        else:
            catalog = [_random_exercise(rng, i) for i in range(rng.randint(0, 12))]
            if rng.random() < 0.5:
                catalog += rng.sample([dict(e) for e in CATALOG.exercises], 5)
        old = L.ltf.build_diagnosis(copy.deepcopy(pillars), key, L.lta.TRAINING_MODALITIES_METADATA.get(key, {}),
                                    copy.deepcopy(catalog))
        new = td.build_diagnosis(copy.deepcopy(pillars), key, td.modality_meta(key), copy.deepcopy(catalog))
        assert same(old, new), case
        assert same(L.ltf.legacy_lists(old), td.legacy_lists(new))
        kinds |= {e["tipo"] for e in new["exercicios"]}
    assert kinds == set(td.KINDS)


@pytest.mark.legacy
def test_legacy_composition_uses_the_given_catalog():
    scene = random_scene(4, n_kenshi=1)
    result = analyze_training_legacy(scene.histories, scene.fps, modality_override="suburi", catalog=[])
    profiles = result["kendokas"] + [k for s in result["sub_sessions"] + result["modality_blocks"]
                                     for k in s["kendokas"]]
    assert profiles and all(p["recommended_exercises"] == [] and p["diagnosis"]["plano"] == [] for p in profiles)


# --- Modo explícito ------------------------------------------------------------------------------

def _values(k):
    return {name: round(m.value, 1) for p in (k.movimentacao, k.precisao, k.constancia)
            for name, m in p.submetrics.items() if m.measured}


def test_diagnose_equals_legacy_when_the_same_things_are_measured():
    checked = 0
    for seed in range(80):
        scene = random_scene(seed, fps=LEGACY_FPS, complete=True)
        key = random.Random(seed).choice(list(MODALITIES))
        old = analyze_training_legacy(scene.histories, scene.fps, modality_override=key)
        new = analyze_training(scene.histories, scene.fps, modality_key=key)
        for o, n in zip(old["kendokas"], new.kenshis):
            legacy_values = {name: v for g in GROUPS for name, v in o["pillars"][g].items()}
            reps = [{k: v for k, v in td._rep_dict(i, r, lambda p, fps=scene.fps: p / fps).items() if k != "_pos"}
                    for i, r in enumerate(n.repetitions)]
            if legacy_values != _values(n) or reps != o["pillars"]["rep_details"]:
                continue   # G2, G5 ou G6b mudaram alguma medida
            d, od = diagnose(n, key, CATALOG, scene.fps), o["diagnosis"]
            assert [(f.metric, f.value, f.severity, f.where, list(f.causes), [m.value for m in f.moments])
                    for f in d.findings] == [(f["metrica"], f["valor"], f["gravidade"], f["onde"], f["causas"],
                                              [m["valor"] for m in f["momentos"]]) for f in od["achados"]]
            assert [(s.metric, s.value, s.text) for s in d.strengths] == [
                (s["metrica"], s["valor"], s["texto"]) for s in od["pontos_fortes"]]
            assert [(e.exercise_id, e.kind, e.reason, e.dose, e.format, e.level, e.target) for e in d.exercises] == [
                (e["id"], e["tipo"], e["motivo"], e["dose"], e["formato"], e["nivel"], e["target"])
                for e in od["exercicios"]]
            assert list(d.plan) == od["plano"] and d.exercises_reason is None
            assert [(g.metric, g.current, g.target, g.text) for g in d.goals] == [
                (g["metrica"], g["atual"], g["meta"], g["texto"]) for g in od["metas"]]
            assert d.repetitions_analyzed == od["repeticoes_analisadas"]
            checked += 1
    assert checked >= 8   # 9 praticantes em 80 cenas (os demais diferem por G2, G5 ou G6b)


def test_d1_unmeasured_metrics_are_not_findings_nor_strengths():
    hist = [{"NOSE": {"x": 0.5, "y": 0.2}}] * 90
    k = kenshi_training("KENSHI_01", hist, [(0, 90)], [], "kihon", 30.0)
    d = diagnose(k, "kihon", CATALOG, 30.0)
    assert {f.metric for f in d.findings} | {s.metric for s in d.strengths} == {"adequacao_cadencia"}
    assert {u.metric: u.reason for u in d.unmeasured} == {
        name: m.reason for p in (k.movimentacao, k.precisao, k.constancia)
        for name, m in p.submetrics.items() if not m.measured}
    assert [u.metric for u in d.unmeasured] == [m for m in td.METRICS if m != "adequacao_cadencia"]
    blind = kenshi_training("KENSHI_01", hist, [(0, 90)], [_strike(30), _strike(60)], "kihon", 30.0)
    d_blind = diagnose(blind, "kihon", CATALOG, 30.0)   # repetições sem nenhuma medida no impacto
    assert d_blind.repetitions_analyzed == 2 and all(f.moments == () for f in d_blind.findings)
    # O legado mede o mesmo histórico com notas padrão e as apresenta como pontos fortes.
    from senpai_ai_engine.training import legacy as tl

    old = td.build_diagnosis(tl.pillar_metrics(hist, [], "kihon", 30.0), "kihon", td.modality_meta("kihon"),
                             CATALOG.exercises)
    assert {"regularidade_ritmo", "controle_linha_centro"} <= {s["metrica"] for s in old["pontos_fortes"]}


def _posture_hist(n, tilted_from):
    def pose(f):
        dx = 0.1 if f >= tilted_from else 0.0
        return {"NOSE": {"x": 0.5, "y": 0.2}, "RIGHT_WRIST": {"x": 0.5, "y": 0.3},
                "LEFT_SHOULDER": {"x": 0.45 + dx, "y": 0.3}, "LEFT_HIP": {"x": 0.45, "y": 0.6}}
    return [pose(f) for f in range(n)]


def test_moments_point_to_the_repetitions():
    hist = _posture_hist(300, 150)
    strikes = [_strike(f) for f in (30, 60, 150, 180, 280)]
    k = kenshi_training("KENSHI_01", hist, [(0, 300)], strikes, "suburi", 30.0)
    d = diagnose(k, "suburi", CATALOG, 30.0, time_s=lambda pos: pos / 10.0)
    by = {f.metric: f for f in d.findings}
    fadiga, ritmo = by["resistencia_fadiga"], by["regularidade_ritmo"]
    assert [(m.position, m.value, m.detail) for m in fadiga.moments] == [(180, None, "início do último terço")]
    assert fadiga.where == "A queda aparece a partir de 00:18."     # instante pelo relógio dado
    assert [m.position for m in ritmo.moments] == [60, 150, 280]
    assert ritmo.moments[0].detail.startswith("aceleração") and ritmo.moments[2].detail.startswith("pausa")
    assert "verticalidade_coluna" in {s.metric for s in d.strengths}   # média 80: na referência
    assert d.repetitions_analyzed == 5 and d.exercises and d.goals


def test_without_modality_there_are_no_exercises():
    k = kenshi_training("KENSHI_01", _posture_hist(300, 150), [(0, 300)], [], None, 30.0)
    d = diagnose(k, None, CATALOG, 30.0)
    assert d.findings and d.goals
    assert d.exercises == () and d.plan == () and d.exercises_reason == td.NO_EXERCISES
    assert {u.metric for u in d.unmeasured} >= {"adequacao_cadencia", "kikentai_sincronismo"}


# --- Documento ----------------------------------------------------------------------------------

def test_document_carries_the_diagnosis():
    scene = _scene_for_video()
    tracked = track_training(_batches(scene.n_frames, 30.0), FakeEstimator(pose_frames(scene)), "treino", 30.0)
    read = SimpleNamespace(status="COMPLETO", reason=None, frames_kept=scene.n_frames, frames_consumed=scene.n_frames,
                           container_frame_count=scene.n_frames, frame_step=1, fps=30.0, fps_source="instantes",
                           container_fps=30.0, variable_fps=False, first_timestamp_ms=0.0,
                           last_timestamp_ms=(scene.n_frames - 1) * 1000 / 30)
    doc = training_document(analyze_training(tracked.histories, 30.0, modality_key="kirikaeshi"), tracked, read, None)
    schemas.validate(doc)
    assert doc["diagnosis_rules"] == {"source": "legado v0.4.2.0", "calibrated": False, "language": "pt-BR",
                                      "catalog": {"version": 1, "sha256": CATALOG.sha256, "reviewed": False}}
    ids = {e["id"] for e in CATALOG.exercises}
    for k in doc["kenshis"] + [k for b in doc["blocks"] for k in b["kenshis"]]:
        d = k["diagnosis"]
        assert d["exercises"] and {e["id"] for e in d["exercises"]} <= ids and d["exercises_reason"] is None
        instants = [{"frame": r["frame"], "timestamp_ms": r["timestamp_ms"]} for r in k["repetitions"]]
        assert all(m["at"] in instants for f in d["findings"] for m in f["moments"])
    assert all("diagnosis" not in k for s in doc["segments"] for k in s["kenshis"])
    # O texto "onde" usa o instante real do vídeo (aqui, deslocado em 60 s), não posição / fps.
    late = replace(tracked, timestamps_ms=tuple(ts + 60_000.0 for ts in tracked.timestamps_ms))
    shifted = training_document(analyze_training(late.histories, 30.0, modality_key="kirikaeshi"), late, read, None)
    timed = [f for k in shifted["kenshis"] for f in k["diagnosis"]["findings"] if f["moments"]]
    assert timed and all(td.fmt_time(f["moments"][0]["at"]["timestamp_ms"] / 1000) in f["where"] for f in timed)
    assert all(f["where"].count("00:") == 0 for f in timed)

    no_modality = training_document(analyze_training(tracked.histories, 30.0), tracked, read, None, CATALOG)
    schemas.validate(no_modality)
    assert all(k["diagnosis"]["exercises"] == [] and k["diagnosis"]["exercises_reason"] == td.NO_EXERCISES
               for k in no_modality["kenshis"])
    reviewed = catalog_from_document({"versao": 3, "revisado": True, "exercicios": []})
    other = training_document(analyze_training(tracked.histories, 30.0, modality_key="suburi"), tracked, read, None,
                              reviewed)
    schemas.validate(other)
    assert other["diagnosis_rules"]["catalog"] == {"version": 3, "sha256": reviewed.sha256, "reviewed": True}
    assert all(k["diagnosis"]["exercises"] == [] for k in other["kenshis"])


def test_values_are_rounded_before_the_reference_like_the_legacy():
    # Verticalidade média de 79,96: o legado arredonda para 80,0 (na referência) antes de comparar.
    pose = {"NOSE": {"x": 0.5, "y": 0.2}, "LEFT_SHOULDER": {"x": 0.5001, "y": 0.3}, "LEFT_HIP": {"x": 0.45, "y": 0.6}}
    k = kenshi_training("KENSHI_01", [pose] * 90, [(0, 90)], [], "suburi", 30.0)
    assert k.movimentacao.submetrics["verticalidade_coluna"].value == pytest.approx(79.96)
    d = diagnose(k, "suburi", CATALOG, 30.0)
    assert ("verticalidade_coluna", 80.0) in {(s.metric, s.value) for s in d.strengths}
    assert "verticalidade_coluna" not in {f.metric for f in d.findings}


def test_each_block_is_diagnosed_with_its_own_modality():
    from senpai_ai_engine.training import Segment
    from senpai_ai_engine.training import measured as tm

    scene = _scene_for_video()
    tracked = track_training(_batches(scene.n_frames, 30.0), FakeEstimator(pose_frames(scene)), "treino", 30.0)
    read = SimpleNamespace(status="COMPLETO", reason=None, frames_kept=scene.n_frames, frames_consumed=scene.n_frames,
                           container_frame_count=scene.n_frames, frame_step=1, fps=30.0, fps_source="instantes",
                           container_fps=30.0, variable_fps=False, first_timestamp_ms=0.0,
                           last_timestamp_ms=(scene.n_frames - 1) * 1000 / 30)
    segs = [Segment(0, 300, "kihon", tm.MANUAL), Segment(300, 600, "suburi", tm.MANUAL)]
    doc = training_document(analyze_training(tracked.histories, 30.0, segments=segs), tracked, read, None)
    schemas.validate(doc)
    assert all(k["diagnosis"]["exercises_reason"] == td.NO_EXERCISES for k in doc["kenshis"])  # vídeo misto
    assert [b["modality_key"] for b in doc["blocks"]] == ["kihon", "suburi"]
    for b in doc["blocks"]:
        assert all(k["diagnosis"]["exercises"] and k["diagnosis"]["exercises_reason"] is None for k in b["kenshis"])
