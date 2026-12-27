"""Modo treino (#25): composição idêntica ao legado, modo explícito, documento e vídeo."""

from __future__ import annotations

import copy
import hashlib
import json
import math
import random
import sys
from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
pytest.importorskip("scipy")

import senpai_schemas as schemas
from conftest import LEGACY_ROOT
from match_scene import MODEL
from senpai_schemas import COCO17_KEYPOINTS, Keypoint, Person, PoseFrame
from training_scene import Kenshi, Phase, pose_at, random_scene

from senpai_ai_engine.measured import Measurement
from senpai_ai_engine.pipeline import PipelineError
from senpai_ai_engine.strikes.measured import ActionCheck, DetectedStrike
from senpai_ai_engine.training import (
    MODALITIES,
    Segment,
    analyze_training,
    analyze_training_legacy,
    analyze_training_video,
    kenshi_training,
    segments_from_ms,
    suggest_modality,
    track_training,
    training_document,
    validate_segments,
)
from senpai_ai_engine.training import legacy as tl
from senpai_ai_engine.training import measured as tm

LEGACY_FPS = 1000 / 33.3
W, H = 320, 240


# --- Oráculo ------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def legacy_training():
    if str(LEGACY_ROOT) not in sys.path:
        sys.path.insert(0, str(LEGACY_ROOT))
    try:
        import src.analytics.event_spotter as lspot  # type: ignore[import-not-found]
        import src.analytics.multimodal_yuko_datotsu as lyk  # type: ignore[import-not-found]
        import src.analytics.training_analyzer as lta  # type: ignore[import-not-found]
        import src.analytics.training_feedback as ltf  # type: ignore[import-not-found]
    except ImportError as exc:  # pragma: no cover - depende do ambiente
        pytest.skip(f"legado indisponível: {exc}")
    mp = pytest.MonkeyPatch()
    for mod in (lta, lyk):  # nada vai para o log do legado
        mp.setattr(mod, "log_event", lambda *a, **k: None)

    # O diagnóstico lê o catálogo congelado do legado (só leitura); o conhecimento aprendido lê data/.
    mp.setattr(ltf, "CATALOG_PATH", str(LEGACY_ROOT / "config" / "exercise_catalog.json"))
    mp.setattr(ltf, "_catalog_cache", None)

    def analyzer():
        an = lta.TrainingAnalyzer()
        an._get_modality_knowledge = lambda *a, **k: ([], [])
        return an

    yield SimpleNamespace(lta=lta, ltf=ltf, EventSpotter=lspot.EventSpotter, analyzer=analyzer)
    mp.undo()


DROP_KENDOKA = {"default_name", "custom_name", "display_name", "role", "kinesthetic_deviations",
                "kinesthetic_insights", "modality_breakdown"}
DROP_SESSION = {"modality_name", "modality_category", "justification"}
DROP_BLOCK = DROP_SESSION | {"description", "focus_areas", "learned_principles", "web_sources", "intervals_label"}


def _clean_pillars(p):
    return {k: v for k, v in p.items() if k not in ("forma", "forma_submetrics")}


def _clean_kendoka(k):
    out = {a: b for a, b in k.items() if a not in DROP_KENDOKA}
    out["pillars"] = _clean_pillars(out["pillars"])
    return out


def _clean(result):
    keys = ("modality_key", "detection_confidence", "detection_method", "is_manual_override", "duration_seconds",
            "total_frames_analyzed")
    out = {k: result[k] for k in keys}
    out["kendokas"] = [_clean_kendoka(k) for k in result["kendokas"]]
    out["sub_sessions"] = [{**{a: b for a, b in s.items() if a not in DROP_SESSION},
                            "kendokas": [_clean_kendoka(k) for k in s["kendokas"]]} for s in result["sub_sessions"]]
    out["modality_blocks"] = [{**{a: b for a, b in s.items() if a not in DROP_BLOCK},
                               "kendokas": [_clean_kendoka(k) for k in s["kendokas"]]}
                              for s in result["modality_blocks"]]
    return out


def legacy_session(L, histories, fps, override=None, segments=None, meta=None):
    """Transcrição de pipeline.py:1220-1270 (golpes de cada praticante e ``analyze_multi_session``)."""
    spotter = L.EventSpotter()
    strikes = {}
    for k, h in histories.items():
        if len([p for p in h if p]) < 10:
            continue
        strikes[k] = spotter.detect_strikes(h, fps=fps, attacker_id=k, attacker_name=k, filter_out_of_bounds=False)
    result = L.analyzer().analyze_multi_session(
        kenshi_histories=histories, detected_strikes_by_kenshi=strikes, modality_override=override, fps=fps,
        custom_kendoka_names=None, kenshis_metadata=meta, session_segments_override=segments, model_prediction=None,
    )
    return _clean(result.to_dict()), strikes


def same(a, b) -> bool:
    """Igualdade exata (tolerância 0); NaN é igual a NaN (G6b)."""
    if isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b):
        return True
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def both(L, histories, fps, override=None, segments=None, meta=None):
    old, strikes = legacy_session(L, copy.deepcopy(histories), fps, override, segments, meta)
    new = analyze_training_legacy(copy.deepcopy(histories), fps, override, segments, meta)
    reps = new.pop("repetitions")
    assert [s.impact_frame for s in reps] == sorted(s.impact_frame for v in strikes.values() for s in v)
    return old, new


# --- Composição idêntica ao legado --------------------------------------------------------------

@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(30))
def test_legacy_session_matches_legacy(legacy_training, seed):
    scene = random_scene(seed, aligned=seed % 3 != 0)
    old, new = both(legacy_training, scene.histories, scene.fps)
    assert same(old, new)


@pytest.mark.legacy
def test_legacy_session_covers_the_modalities_and_windows(legacy_training):
    keys, windows = set(), set()
    for seed in range(60):
        scene = random_scene(seed, aligned=seed % 3 != 0)
        result = analyze_training_legacy(scene.histories, scene.fps)
        keys |= {s["modality_key"] for s in result["sub_sessions"]}
        windows.add(len(result["sub_sessions"]) > 1)
    assert {"suburi", "ashi_sabaki", "kirikaeshi", "kakari_geiko", "uchikomi_geiko", "waza_geiko", "kihon",
            "ji_geiko"} <= keys
    assert windows == {True, False}


@pytest.mark.legacy
def test_legacy_long_video_and_overrides_match_legacy(legacy_training):
    scene = random_scene(3, fps=10.0, n_frames=3800, n_kenshi=2)  # > 6 min: janelas de 30 s
    old, new = both(legacy_training, scene.histories, scene.fps)
    assert same(old, new) and new["sub_sessions"][0]["end_frame"] - new["sub_sessions"][0]["start_frame"] >= 300
    scene = random_scene(5, aligned=False)
    for override in ("kirikaeshi", "suburi", "nao_existe", None):
        old, new = both(legacy_training, scene.histories, scene.fps, override=override)
        assert same(old, new)
    total = scene.n_frames / scene.fps
    variants = [
        [{"start_seconds": 0, "end_seconds": 20, "modality_key": "kihon"},
         {"start_seconds": 20, "end_seconds": total, "modality_key": "auto"}],
        [{"start_timestamp": "00:05", "end_timestamp": "00:00:30", "modality_key": "waza_geiko"},
         {"start": "31.5s", "end": "", "modality_key": "suburi"}, "não é dict"],
        [{"start_time": "x:1", "end_time": "1:2:3:4", "modality_key": None},
         {"start_seconds": 40, "end_seconds": 10, "modality_key": "kirikaeshi"}],
        [{"start_seconds": 2, "end_seconds": 12, "modality_key": "uchikomi_geiko", "detection_method": "MODELO",
          "detection_confidence": 0.61},
         {"start_seconds": 12, "end_seconds": 26, "modality_key": "uchikomi_geiko"},
         {"start_seconds": 26, "end_seconds": total, "modality_key": "kirikaeshi", "detection_method": "MODELO"}],
        [{"start": "..", "end": "1.2.3", "modality_key": "auto"}],
    ]
    for segs in variants:
        old, new = both(legacy_training, scene.histories, scene.fps, segments=segs)
        assert same(old, new)
    # Modalidade e trechos informados juntos: os trechos mandam nos blocos, a modalidade da sessão fica.
    old, new = both(legacy_training, scene.histories, scene.fps, override="kihon", segments=variants[0][:1] + [
        {"start_seconds": 20, "end_seconds": total, "modality_key": "suburi"}])
    assert same(old, new) and new["modality_key"] == "kihon" and new["is_manual_override"]
    assert {b["modality_key"] for b in new["modality_blocks"]} == {"kihon", "suburi"}


@pytest.mark.legacy
def test_legacy_metadata_and_empty_session_match_legacy(legacy_training):
    scene = random_scene(9, n_kenshi=3)
    meta = [{"kenshi_id": "KENSHI_02", "presence_frames": 77, "presence_intervals": [(3, 80)], "reentry_count": 2}]
    old, new = both(legacy_training, scene.histories, scene.fps, meta=meta)
    assert same(old, new)
    old, new = both(legacy_training, {}, 30.0)
    assert same(old, new) and new["kendokas"] == []
    few = {"KENSHI_01": [None] * 40 + [{"NOSE": {"x": 0.5, "y": 0.2}}] * 5}  # menos de 10 poses: sem golpes
    old, new = both(legacy_training, few, 30.0)
    assert same(old, new)


@pytest.mark.legacy
def test_time_helpers_match_legacy(legacy_training):
    lta = legacy_training.lta
    values = [None, 0, 12, 7.5, -3, True, "", "  ", "01:30", "1:02:03", "00:00:07.5", "12.5s", "abc", "1.2.3",
              "x:1", "1:2:3:4", "-5", "3min"]
    for v in values:
        assert same(tl.parse_mmss(v, 4.0), lta.parse_training_mmss(v, 4.0))
    for s in (0, 0.4, 59.6, 61, 3599.5, 3600, 7322.2, None, -8):
        assert tl.format_mmss(s) == lta.format_training_mmss(s)


@pytest.mark.legacy
def test_detect_modality_matches_legacy_in_every_branch(legacy_training):
    an = legacy_training.analyzer()
    seen = set()
    rng = random.Random(7)
    for i in range(400):
        scene = random_scene(1000 + i % 40, n_frames=rng.choice([60, 300, 900]))
        hist = list(scene.histories.values())
        primary = hist[0]
        secondary = hist[1] if len(hist) > 1 and rng.random() < 0.8 else None
        n = rng.choice([0, 1, 2, 3, 5, 9, 14, 20, 30])
        types = [rng.choice(["MEN", "KOTE", "DO", "men"]) for _ in range(n)]
        if rng.random() < 0.4:
            types = ["MEN"] * n
        sonkyo = rng.random() < 0.4
        new = tl.detect_modality(primary, secondary, types, scene.fps, sonkyo)
        old = an.detect_training_modality(primary, secondary, [SimpleNamespace(type=t) for t in types], scene.fps,
                                          sonkyo)
        assert new == old[:2]
        seen.add(new[0])
    assert seen >= {"suburi", "ashi_sabaki", "kirikaeshi", "kakari_geiko", "uchikomi_geiko", "shiai_geiko",
                    "shinsa", "waza_geiko", "kihon", "ji_geiko"}
    assert tl.movement_energy([{"A": {"x": 0, "y": 0}}], ["A"]) == 0.0
    gaps = [{"A": {"x": 0.1, "y": 0.2}}, None, {"A": {"x": 0.3, "y": 0.2}}, {}, {"A": {"x": 0.2, "y": 0.4}},
            {"A": {"x": 0.25, "y": 0.4}}]
    assert tl.movement_energy(gaps, ["A", "B"]) == an._calculate_movement_energy(gaps, ["A", "B"]) > 0
    assert tl.modality_blocks([], {}, {}, 30.0) == an.build_modality_blocks([], {}, {}) == []


@pytest.mark.legacy
def test_kikentai_matches_legacy(legacy_training):
    ltf = legacy_training.ltf
    rng = random.Random(3)
    measured = 0
    for i in range(300):
        scene = random_scene(2000 + i % 30, complete=rng.random() < 0.5)
        hist = next(iter(scene.histories.values()))
        idx = rng.randrange(-2, len(hist) + 2)
        fps = rng.choice([30.0, 60.0, 0.0])
        new, old = tl.measure_kikentai(hist, idx, fps), ltf.measure_kikentai(hist, idx, fps)
        assert new == old
        measured += new is not None
    assert measured > 20
    one = [{"RIGHT_ANKLE": {"x": 0.5, "y": 0.9}, "LEFT_SHOULDER": {"x": 0.4, "y": 0.3},
            "LEFT_HIP": {"x": 0.4, "y": 0.6}}]
    assert tl.measure_kikentai(one, 0, 30.0) == ltf.measure_kikentai(one, 0, 30.0) is None
    tiny = [{"RIGHT_ANKLE": {"x": 0.5, "y": 0.9}, "LEFT_SHOULDER": {"x": 0.4, "y": 0.6},
             "LEFT_HIP": {"x": 0.4, "y": 0.6}}] * 9
    assert tl.measure_kikentai(tiny, 4, 30.0) == ltf.measure_kikentai(tiny, 4, 30.0) is None


@pytest.mark.legacy
def test_pillar_metrics_match_legacy(legacy_training):
    an = legacy_training.analyzer()
    rng = random.Random(11)
    for i in range(120):
        scene = random_scene(3000 + i, aligned=rng.random() < 0.5)
        hist = next(iter(scene.histories.values()))
        strikes = [SimpleNamespace(impact_frame=rng.randrange(-5, len(hist) + 30)) for _ in range(rng.randrange(6))]
        strikes.sort(key=lambda s: s.impact_frame)
        key = rng.choice(list(MODALITIES) + ["desconhecida"])
        presence = rng.choice([None, 0.0, 4.2, 30.0])
        offset = rng.choice([0, 0, 15, 400])
        a, b = sorted(rng.randrange(len(hist) + 1) for _ in range(2))
        part = hist[a:b] if rng.random() < 0.5 else hist
        new = tl.pillar_metrics(part, strikes, key, scene.fps, presence, offset)
        old = an.calculate_pillar_metrics(part, strikes, key, scene.fps, presence, offset).to_dict()
        assert same(new, _clean_pillars(old))
    assert same(tl.pillar_metrics([None, None], [], "suburi"),
                _clean_pillars(an.calculate_pillar_metrics([None, None], [], "suburi").to_dict()))


@pytest.mark.legacy
@pytest.mark.filterwarnings("ignore:Mean of empty slice", "ignore:invalid value encountered")
def test_g6b_legacy_fatigue_can_be_nan(legacy_training):
    """Sem ombro esquerdo em metade das poses, a fadiga do legado vira NaN (G6b)."""
    an = legacy_training.analyzer()
    base = random_scene(4, complete=True, n_kenshi=1)
    hist = copy.deepcopy(next(iter(base.histories.values())))[:120]
    for lm in hist[:70]:
        lm.pop("LEFT_SHOULDER")
    old = an.calculate_pillar_metrics(hist, [], "suburi", 30.0).to_dict()
    new = tl.pillar_metrics(hist, [], "suburi", 30.0)
    assert math.isnan(old["constancia_submetrics"]["resistencia_fadiga"]) and same(new, _clean_pillars(old))
    measured = kenshi_training("KENSHI_01", hist, [(0, len(hist))], [], "suburi", 30.0)
    fadiga = measured.constancia.submetrics["resistencia_fadiga"].value
    assert fadiga is not None and 50.0 <= fadiga <= 100.0  # metades das 50 notas de postura


# --- Modo explícito: igual ao legado onde as regras coincidem ---------------------------------

def _rep_values(rep):
    return {"centro": rep.center, "alvo": rep.target, "postura": rep.posture, "furikaburi": rep.furikaburi,
            "kikentai_ms": rep.kikentai_ms, "kikentai": rep.kikentai}


@pytest.mark.parametrize("seed", range(12))
def test_measured_equals_legacy_with_complete_poses(seed):
    """Pose completa e modalidade informada: só G5 (amplitude) separa os dois modos."""
    scene = random_scene(seed, fps=LEGACY_FPS, complete=True)
    key = random.Random(seed).choice(list(MODALITIES))
    old = analyze_training_legacy(scene.histories, scene.fps, modality_override=key)
    new = analyze_training(scene.histories, scene.fps, modality_key=key)
    assert new.modality_key == key and len(old["kendokas"]) == len(new.kenshis)
    for o, n in zip(old["kendokas"], new.kenshis):
        assert o["kendoka_id"] == n.kenshi_id
        assert [r["impact_frame"] for r in o["repetition_timeline"]] == [r.strike.impact_frame for r in n.repetitions]
        p = o["pillars"]
        for name in ("verticalidade_coluna", "nivelamento_ombros", "alinhamento_base_pes"):
            assert round(n.movimentacao.submetrics[name].value, 1) == p["movimentacao_submetrics"][name]
        assert round(n.movimentacao.submetrics["amplitude_furikaburi"].value, 1) <= min(
            100.0, p["movimentacao_submetrics"]["amplitude_furikaburi"])
        for name, value in p["precisao_submetrics"].items():
            m = n.precisao.submetrics[name]
            assert m.value is None or round(m.value, 1) == value
        for name, value in p["constancia_submetrics"].items():
            m = n.constancia.submetrics[name]
            assert m.value is None or round(m.value, 1) == value
        assert round(n.cadence_cpm, 1) == p["cadence_cpm"]
        if n.interval_std_s is not None:
            assert round(n.interval_std_s, 3) == p["cadence_std_dev_seconds"]
        if n.precisao.score is not None:
            assert round(n.precisao.score, 1) == p["precisao"]
        if n.constancia.score is not None:
            assert round(n.constancia.score, 1) == p["constancia"]
        for od, nr in zip(p["rep_details"], n.repetitions):
            for k, v in _rep_values(nr).items():
                assert (v if v is None or k == "kikentai_ms" else round(v, 1)) == od.get(k)


def test_g5_furikaburi_amplitude_is_capped():
    hist = [{"RIGHT_WRIST": {"x": 0.5, "y": 0.05}, "NOSE": {"x": 0.5, "y": 0.25}}] * 40
    old = tl.pillar_metrics(hist, [], "suburi", 30.0)
    new = kenshi_training("KENSHI_01", hist, [(0, 40)], [], "suburi", 30.0)
    assert old["movimentacao_submetrics"]["amplitude_furikaburi"] == 120.0
    assert new.movimentacao.submetrics["amplitude_furikaburi"].value == 100.0


# --- Modo explícito: regras aprovadas ------------------------------------------------------------

def test_g2_unmeasured_metrics_have_reasons():
    hist = [{"NOSE": {"x": 0.5, "y": 0.2}}] * 40
    k = kenshi_training("KENSHI_01", hist, [(0, 40)], [], "kihon", 30.0)
    mov, prec, const = k.movimentacao, k.precisao, k.constancia
    assert mov.score is prec.score is const.score is k.overall is None
    assert mov.reason == ("submétrica obrigatória sem medida: verticalidade_coluna, nivelamento_ombros, "
                          "alinhamento_base_pes, amplitude_furikaburi")
    assert prec.submetrics["trajetoria_alvo"] == Measurement(None, "nenhuma repetição")
    assert prec.submetrics["kikentai_sincronismo"].reason == "nenhuma repetição"
    assert const.submetrics["regularidade_ritmo"].reason == "0 repetições (mínimo 3)"
    assert const.submetrics["resistencia_fadiga"].reason == "0 frames com ombro e quadril esquerdos (mínimo 30)"
    assert const.submetrics["adequacao_cadencia"].value == 95.0 - 10 * 3.0  # cadência 0 é medida (kihon: 10-30)
    assert k.cadence_cpm == 0.0 and k.interval_std_s is None and k.repetitions == ()


def _strike(frame, kind="MEN"):
    return DetectedStrike("KENSHI_01", max(0, frame - 10), frame, frame + 25, 30.0, kind, None, 0.05,
                          ActionCheck("ATTACK", 0.05, False), True)


def test_precision_reasons_and_kikentai_branches():
    hist = [{"NOSE": {"x": 0.5, "y": 0.2}, "LEFT_SHOULDER": {"x": 0.45, "y": 0.3}, "LEFT_HIP": {"x": 0.45, "y": 0.6}}] * 90
    strikes = [_strike(20), _strike(50), _strike(80)]
    k = kenshi_training("KENSHI_01", hist, [(0, 90)], strikes, "kihon", 30.0)
    assert k.precisao.submetrics["trajetoria_alvo"].reason == \
        "pulso direito ou nariz ausente no impacto de todas as repetições"
    assert k.precisao.submetrics["kikentai_sincronismo"].reason == "o pé do fumikomi foi medido em 0 de 3 repetições (mínimo 2)"
    assert [r.posture for r in k.repetitions] == [100.0] * 3 and k.repetitions[0].furikaburi is None
    assert k.constancia.submetrics["regularidade_ritmo"].value == 100.0 and k.interval_std_s == 0.0
    suburi = kenshi_training("KENSHI_01", hist, [(0, 90)], strikes, "suburi", 30.0)
    assert suburi.precisao.submetrics["kikentai_sincronismo"].reason == "não se aplica a esta modalidade (sem fumikomi)"
    none = kenshi_training("KENSHI_01", hist, [(0, 90)], strikes, None, 30.0)
    assert none.precisao.submetrics["kikentai_sincronismo"].reason == tm.NO_MODALITY
    assert none.constancia.submetrics["adequacao_cadencia"].reason == tm.NO_MODALITY
    assert kenshi_training("KENSHI_01", [None] * 5, [(0, 5)], [], "kihon", 30.0) is None


def test_cadence_fit_branches():
    hist = [{"NOSE": {"x": 0.5, "y": 0.2}}] * 600  # 20 s
    def fit(n, key):
        strikes = [_strike(10 + i * (580 // max(1, n))) for i in range(n)]
        return kenshi_training("KENSHI_01", hist, [(0, 600)], strikes, key, 30.0).constancia.submetrics[
            "adequacao_cadencia"].value
    assert fit(5, "kihon") == 95.0                  # 15 cpm, dentro de 10-30
    assert fit(2, "kihon") == pytest.approx(95.0 - (10 - 6) * 3.0)
    assert fit(14, "kihon") == pytest.approx(max(60.0, 95.0 - (42 - 30) * 1.5))


def test_kikentai_measured_with_fumikomi():
    scene = random_scene(21, fps=LEGACY_FPS, complete=True, n_kenshi=2)
    result = analyze_training(scene.histories, scene.fps, modality_key="kirikaeshi")
    measured = [k for k in result.kenshis if k.precisao.submetrics["kikentai_sincronismo"].measured]
    assert measured and all(k.precisao.score is not None for k in measured)


def test_g3_g4_modality_not_informed_and_suggestion():
    scene = random_scene(5, fps=LEGACY_FPS)
    result = analyze_training(scene.histories, scene.fps)
    assert result.modality_key is None
    assert [s.segment for s in result.segments] == [Segment(0, scene.n_frames, None, tm.NOT_INFORMED)]
    assert result.blocks == ()
    for k in result.kenshis:
        assert k.overall is None and k.constancia.submetrics["adequacao_cadencia"].reason == tm.NO_MODALITY
    legacy = analyze_training_legacy(scene.histories, scene.fps)
    assert [(a, b, key) for a, b, key in result.suggestion.segments] == [
        (s["start_frame"], s["end_frame"], s["modality_key"]) for s in legacy["sub_sessions"]]
    assert result.suggestion.has_sonkyo is False


def test_k1_suggestion_receives_real_sonkyo():
    from test_sonkyo import history as sonkyo_history

    rng = random.Random(4)
    hists = {"KENSHI_01": sonkyo_history(rng, 30.0, 45, [(0.5, 3.0)]),
             "KENSHI_02": sonkyo_history(rng, 30.0, 45, [(0.5, 3.0)])}
    sug = suggest_modality(hists, {"KENSHI_01": (), "KENSHI_02": ()}, len(hists["KENSHI_01"]), 30.0)
    # O Sonkyō só conta nas janelas das pontas do vídeo, como no legado.
    assert sug.has_sonkyo is True
    assert sug.segments == ((0, 300, "shinsa"), (300, 1200, "ashi_sabaki"), (1200, 1350, "shinsa"))
    solo = suggest_modality({"KENSHI_01": hists["KENSHI_01"]}, {}, len(hists["KENSHI_01"]), 30.0)
    assert solo.segments and solo.has_sonkyo is True
    assert tl.detect_modality(hists["KENSHI_01"], hists["KENSHI_02"], ["MEN"] * 6, 30.0, True)[0] == "shiai_geiko"


def test_segments_blocks_and_whole_modality():
    scene = random_scene(11, fps=LEGACY_FPS, n_frames=1800, n_kenshi=2, complete=True)
    n = scene.n_frames
    segs = [Segment(0, 600, "kihon", tm.MANUAL), Segment(700, 1200, "suburi", tm.MANUAL),
            Segment(1200, n, "kihon", tm.MANUAL)]
    result = analyze_training(scene.histories, scene.fps, segments=segs)
    assert result.modality_key is None
    assert [(b.modality_key, b.segment_indexes, b.frames) for b in result.blocks] == [
        ("kihon", (0, 2), 600 + n - 1200), ("suburi", (1,), 500)]
    assert result.kenshis[0].constancia.submetrics["adequacao_cadencia"].reason == tm.MIXED_MODALITY
    block = result.blocks[0].kenshis[0]
    per_segment = [r.strike.impact_frame for i in (0, 2) for r in result.segments[i].kenshis[0].repetitions]
    assert [r.strike.impact_frame for r in block.repetitions] == per_segment
    partial = analyze_training(scene.histories, scene.fps, segments=[Segment(0, 600, "kihon", tm.MANUAL)])
    assert partial.kenshis[0].constancia.submetrics["adequacao_cadencia"].reason == tm.PARTIAL_MODALITY
    full = analyze_training(scene.histories, scene.fps,
                            segments=[Segment(0, 900, "kihon", tm.MANUAL), Segment(900, n, "kihon", tm.MANUAL)])
    assert full.modality_key == "kihon" and len(full.blocks) == 1


def test_g8_absent_kenshi_is_not_evaluated_in_a_segment():
    scene = random_scene(13, fps=LEGACY_FPS, n_frames=900, n_kenshi=2, complete=True)
    hists = copy.deepcopy(scene.histories)
    hists["KENSHI_02"] = hists["KENSHI_02"][:300] + [None] * 600
    segs = [Segment(0, 300, "kihon", tm.MANUAL), Segment(300, 900, "suburi", tm.MANUAL)]
    new = analyze_training(hists, scene.fps, segments=segs)
    assert [k.kenshi_id for k in new.segments[1].kenshis] == ["KENSHI_01"]
    spec = [{"start_seconds": 0, "end_seconds": 300 / scene.fps, "modality_key": "kihon"},
            {"start_seconds": 300 / scene.fps, "end_seconds": 900 / scene.fps, "modality_key": "suburi"}]
    old = analyze_training_legacy(hists, scene.fps, segments_override=spec)
    absent = next(k for k in old["sub_sessions"][1]["kendokas"] if k["kendoka_id"] == "KENSHI_02")
    assert absent["presence_frames"] == 0 and absent["pillars"]["movimentacao"] > 0  # avaliado com o vídeo todo


def test_g9_blocks_read_the_right_frames():
    rng = random.Random(2)
    ks = Kenshi(0.5, 0.55, [Phase(0, 900, "suburi", 45)], (0, 900), drop_rate=0.0, partial_rate=0.0)
    hist = [pose_at(ks, f, rng) for f in range(900)]
    for f, lm in enumerate(hist):  # o pulso se afasta do centro com o tempo
        lm["RIGHT_WRIST"]["x"] += 0.0004 * f
    hists = {"KENSHI_01": hist}
    segs = [Segment(300, 450, "kihon", tm.MANUAL), Segment(600, 750, "kihon", tm.MANUAL)]
    new = analyze_training(hists, LEGACY_FPS, segments=segs)
    block = new.blocks[0].kenshis[0]
    by_segment = [r for s in new.segments for r in s.kenshis[0].repetitions]
    assert [_rep_values(r) for r in block.repetitions] == [_rep_values(r) for r in by_segment]
    spec = [{"start_seconds": 300 / LEGACY_FPS, "end_seconds": 450 / LEGACY_FPS, "modality_key": "kihon"},
            {"start_seconds": 600 / LEGACY_FPS, "end_seconds": 750 / LEGACY_FPS, "modality_key": "kihon"}]
    old = analyze_training_legacy(hists, LEGACY_FPS, segments_override=spec)
    seg_reps = [r for s in old["sub_sessions"] for r in s["kendokas"][0]["pillars"]["rep_details"]]
    blk_reps = old["modality_blocks"][0]["kendokas"][0]["pillars"]["rep_details"]
    assert len(seg_reps) == len(blk_reps) > 0
    assert [r.get("centro") for r in seg_reps] != [r.get("centro") for r in blk_reps]


def test_g6_fps_invariance_of_cadence():
    def upsample(hist):
        out = []
        for a, b in zip(hist, hist[1:] + [hist[-1]]):
            out.append(a)
            out.append({k: {"x": (a[k]["x"] + b[k]["x"]) / 2, "y": (a[k]["y"] + b[k]["y"]) / 2}
                        for k in a if k in b})
        return out

    scene = random_scene(17, fps=30.0, n_frames=900, n_kenshi=1, complete=True)
    h30 = scene.histories["KENSHI_01"]
    r30 = analyze_training({"KENSHI_01": h30}, 30.0, modality_key="suburi").kenshis[0]
    r60 = analyze_training({"KENSHI_01": upsample(h30)}, 60.0, modality_key="suburi").kenshis[0]
    assert len(r60.repetitions) == len(r30.repetitions) > 3
    assert r60.cadence_cpm == pytest.approx(r30.cadence_cpm)
    assert r60.constancia.submetrics["resistencia_fadiga"].measured


def test_min_valid_poses_and_input_errors():
    pose = {"RIGHT_WRIST": {"x": 0.5, "y": 0.3}, "NOSE": {"x": 0.5, "y": 0.2}}
    few = analyze_training({"KENSHI_01": [pose] * 9 + [None] * 50}, 30.0)
    assert few.strikes == {"KENSHI_01": ()}
    with pytest.raises(ValueError, match="nenhum praticante"):
        analyze_training({}, 30.0)
    with pytest.raises(ValueError, match="tamanhos"):
        analyze_training({"A": [None], "B": [None, None]}, 30.0)
    with pytest.raises(ValueError, match="vazio"):
        analyze_training({"A": []}, 30.0)
    with pytest.raises(ValueError, match="não os dois"):
        analyze_training({"A": [pose] * 20}, 30.0, "kihon", [Segment(0, 5, "kihon", tm.MANUAL)])
    with pytest.raises(ValueError, match="desconhecida"):
        analyze_training({"A": [pose] * 20}, 30.0, "xadrez")
    with pytest.raises(ValueError, match="desconhecida"):
        validate_segments([Segment(0, 5, None, tm.MANUAL)], 20)
    with pytest.raises(ValueError, match="fora do vídeo"):
        validate_segments([Segment(5, 5, "kihon", tm.MANUAL)], 20)
    with pytest.raises(ValueError, match="fora do vídeo"):
        validate_segments([Segment(0, 21, "kihon", tm.MANUAL)], 20)
    with pytest.raises(ValueError, match="sobrepostos"):
        validate_segments([Segment(0, 10, "kihon", tm.MANUAL), Segment(9, 12, "kihon", tm.MANUAL)], 20)
    validate_segments([Segment(0, 10, "kihon", tm.MANUAL), Segment(10, 12, "suburi", tm.MANUAL)], 20)


def test_segments_from_ms():
    stamps = [i * 40.0 for i in range(10)]
    assert segments_from_ms(stamps, [(0, 120, "kihon"), (120, 1000, "suburi")]) == [
        Segment(0, 3, "kihon", tm.MANUAL), Segment(3, 10, "suburi", tm.MANUAL)]
    with pytest.raises(ValueError, match="fim antes"):
        segments_from_ms(stamps, [(50, 50, "kihon")])
    with pytest.raises(ValueError, match="sem frames"):
        segments_from_ms(stamps, [(5000, 6000, "kihon")])


# --- Pose, rastreamento e documento --------------------------------------------------------------

def pose_frames(scene, source_id="treino"):
    frames = []
    for f in range(scene.n_frames):
        persons = []
        for hist in scene.histories.values():
            lm = hist[f]
            if not lm:
                continue
            kps = []
            for name in COCO17_KEYPOINTS:
                p = lm.get(name) or lm.get("NOSE") or next(iter(lm.values()))
                kps.append(Keypoint(name, min(1.0, max(0.0, p["x"])), min(1.0, max(0.0, p["y"])),
                                    0.9 if name in lm else 0.1))
            persons.append(Person(len(persons), 0.9, (0.0, 0.0, 1.0, 1.0), tuple(kps)))
        frames.append(PoseFrame(source_id, f, f * 1000.0 / scene.fps, W, H, MODEL, tuple(persons)))
    return frames


class FakeEstimator:
    def __init__(self, frames, shift=0, drop_last=False):
        self.frames, self.shift, self.drop_last, self.calls = frames, shift, drop_last, 0

    def predict(self, images, source_id, frame_indices, timestamps_ms):
        from dataclasses import replace

        self.calls += 1
        out = [replace(self.frames[i % len(self.frames)], source_id=source_id, frame_index=i + self.shift,
                       timestamp_ms=ts) for i, ts in zip(frame_indices, timestamps_ms)]
        return out[:-1] if self.drop_last else out


def _batches(n, fps, size=8, step=1):
    frames = [SimpleNamespace(index=i, timestamp_ms=i * 1000 / fps, image=np.full((H, W, 3), 90, np.uint8))
              for i in range(0, n, step)]
    return [frames[i:i + size] for i in range(0, len(frames), size)]


def _scene_for_video(seed=31):
    return random_scene(seed, fps=30.0, n_frames=600, n_kenshi=2, complete=True)


def test_track_training_and_document():
    scene = _scene_for_video()
    frames = pose_frames(scene)
    done = []
    tracked = track_training(_batches(scene.n_frames, 30.0) + [[]], FakeEstimator(frames), "treino", 30.0,
                             progress=done.append)
    assert len(tracked) == scene.n_frames and done[-1] == scene.n_frames
    assert set(tracked.histories) == {"KENSHI_01", "KENSHI_02"}
    assert all(len(h) == scene.n_frames for h in tracked.histories.values())
    # Só pontos observados: o adaptador inventa pé e calcanhar a partir do tornozelo.
    assert not any("RIGHT_FOOT_INDEX" in lm or "LEFT_HEEL" in lm
                   for h in tracked.histories.values() for lm in h if lm)
    read = SimpleNamespace(status="COMPLETO", reason=None, frames_kept=scene.n_frames, frames_consumed=scene.n_frames,
                           container_frame_count=scene.n_frames, frame_step=1, fps=30.0, fps_source="instantes",
                           container_fps=30.0, variable_fps=False, first_timestamp_ms=0.0,
                           last_timestamp_ms=(scene.n_frames - 1) * 1000 / 30)
    for kwargs, source in (({}, "NAO_INFORMADA"), ({"modality_key": "kirikaeshi"}, "MANUAL")):
        doc = training_document(analyze_training(tracked.histories, 30.0, **kwargs), tracked, read, "ab" * 32)
        schemas.validate(doc)
        assert doc["modality"]["source"] == source
        assert ("modalidade_nao_informada" in doc["flags"]) == (source == "NAO_INFORMADA")
    reps = [r for k in doc["kenshis"] for r in k["repetitions"]]
    assert reps and all("status" not in r and "is_valid" not in r for r in reps)  # G1: sem veredito
    assert doc["pillar_rules"] == {"source": "legado v0.4.2.0", "calibrated": False}
    segs = [Segment(0, 300, "kihon", tm.MANUAL), Segment(300, 600, "kihon", tm.MANUAL)]
    doc = training_document(analyze_training(tracked.histories, 30.0, segments=segs), tracked, read, None)
    schemas.validate(doc)
    assert doc["modality"] == {"key": "kihon", "source": "POR_TRECHO"} and doc["segments"][1]["last"]["frame"] == 599
    doc = training_document(analyze_training(tracked.histories, 30.0, segments=segs[:1]), tracked,
                            SimpleNamespace(**{**vars(read), "status": "INCOMPLETO", "variable_fps": True}), None)
    schemas.validate(doc)
    assert doc["modality"] == {"key": None, "source": "POR_TRECHO"}
    assert doc["flags"] == ["leitura_incompleta", "fps_variavel"]


def test_track_training_records_reassociations_and_suggestions():
    scene = random_scene(8, fps=30.0, n_frames=900, n_kenshi=1, complete=True)
    hist = scene.histories["KENSHI_01"]
    gap = hist[:300] + [None] * 30 + hist[330:600] + [None] * 200 + hist[800:]
    scene.histories["KENSHI_01"] = gap
    tracked = track_training(_batches(900, 30.0), FakeEstimator(pose_frames(scene)), "treino", 30.0)
    assert tracked.reassociations and tracked.merge_suggestions
    read = SimpleNamespace(status="COMPLETO", reason=None, frames_kept=900, frames_consumed=900,
                           container_frame_count=900, frame_step=1, fps=30.0, fps_source="instantes",
                           container_fps=30.0, variable_fps=False, first_timestamp_ms=0.0, last_timestamp_ms=29966.7)
    doc = training_document(analyze_training(tracked.histories, 30.0), tracked, read, None)
    schemas.validate(doc)
    assert doc["tracking"]["merge_suggestions"][0]["calibrated"] is False
    assert doc["tracking"]["reassociations"][0]["kenshi_id"] == "KENSHI_01"


def test_track_training_errors_and_cancel():
    scene = _scene_for_video()
    frames = pose_frames(scene)
    with pytest.raises(PipelineError) as err:
        track_training([], FakeEstimator(frames), "treino", 30.0)
    assert err.value.code == "sem_frames"
    with pytest.raises(PipelineError, match="poses para"):
        track_training(_batches(60, 30.0), FakeEstimator(frames, drop_last=True), "treino", 30.0)
    with pytest.raises(PipelineError, match="recebeu"):
        track_training(_batches(60, 30.0), FakeEstimator(frames, shift=1), "treino", 30.0)

    class Stop(Exception):
        pass

    class Token:
        def raise_if_cancelled(self, frames_read=0):
            if frames_read >= 16:
                raise Stop(frames_read)

    est = FakeEstimator(frames)
    with pytest.raises(Stop):
        track_training(_batches(60, 30.0), est, "treino", 30.0, cancel=Token())
    assert est.calls == 2


# --- Vídeo inteiro ------------------------------------------------------------------------------

def _write_video(path, n, fps=30.0):
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (W, H))
    for i in range(n):
        writer.write(np.full((H, W, 3), (i * 7) % 255, dtype=np.uint8))
    writer.release()
    return path


@pytest.mark.video
def test_analyze_training_video_end_to_end(tmp_path, monkeypatch):
    pytest.importorskip("senpai_video_engine")
    from senpai_video_engine import CancelToken

    from senpai_ai_engine.training import video as tv

    tracker_fps = []
    real_tracker = tv.TrainingTracker
    monkeypatch.setattr(tv, "TrainingTracker", lambda fps: tracker_fps.append(fps) or real_tracker(fps))

    scene = _scene_for_video()
    frames = pose_frames(scene)
    path = _write_video(tmp_path / "treino_aluno.avi", scene.n_frames)
    done = []
    doc = analyze_training_video(path, FakeEstimator(frames), frame_step=2, batch_size=9, progress=done.append,
                                 cancel=CancelToken())
    schemas.validate(doc)
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    assert doc["source_id"] == sha and "aluno" not in json.dumps(doc)
    assert doc["tracking"]["frames"] == scene.n_frames // 2 and doc["fps"] == pytest.approx(15.0)
    assert tracker_fps == [pytest.approx(15.0)]   # fps do arquivo dividido pelo passo de leitura
    assert all(r["frame"] % 2 == 0 for k in doc["kenshis"] for r in k["repetitions"])
    doc = analyze_training_video(path, FakeEstimator(frames), source_id="t-1",
                                 segments_ms=[(0, 10_000, "kihon"), (10_000, 20_000, "suburi")])
    schemas.validate(doc)
    assert doc["source_id"] == "t-1" and [s["modality_key"] for s in doc["segments"]] == ["kihon", "suburi"]
    assert doc["modality"]["source"] == "POR_TRECHO"


class FakeCapture:
    def __init__(self, n, fps):
        self.n, self.fps, self.pos = n, fps, 0

    def isOpened(self):
        return True

    def release(self):
        pass

    def getBackendName(self):
        return "FAKE"

    def get(self, prop):
        if prop == cv2.CAP_PROP_POS_MSEC:
            return (self.pos - 1) * 33.3
        return {cv2.CAP_PROP_FPS: self.fps, cv2.CAP_PROP_FRAME_COUNT: self.n,
                cv2.CAP_PROP_FRAME_WIDTH: W, cv2.CAP_PROP_FRAME_HEIGHT: H}[prop]

    def read(self):
        if self.pos >= self.n:
            return False, None
        self.pos += 1
        return True, np.full((H, W, 3), 60, np.uint8)


@pytest.mark.video
def test_analyze_training_video_errors(tmp_path):
    venv = pytest.importorskip("senpai_video_engine")
    path = tmp_path / "v.bin"
    path.write_bytes(b"x")
    empty = [PoseFrame("t", 0, 0.0, W, H, MODEL, ())]
    with pytest.raises(PipelineError) as err:
        analyze_training_video(path, FakeEstimator(empty), capture_factory=lambda p: FakeCapture(5, 0.0))
    assert err.value.code == "fps_indisponivel"
    with pytest.raises(PipelineError) as err:
        analyze_training_video(path, FakeEstimator(empty), capture_factory=lambda p: FakeCapture(5, 30.0))
    assert err.value.code == "sem_praticantes"
    token = venv.CancelToken()
    token.cancel()
    with pytest.raises(venv.Cancelled):
        analyze_training_video(path, FakeEstimator(empty), cancel=token, capture_factory=lambda p: FakeCapture(5, 30.0))


# O caminho real com o YOLO26 roda em CPU, em tools/model/tests/test_torch_pose.py (#83).


def test_modalities_match_the_contract():
    enum = schemas.load_schema(schemas.TRAINING_ANALYSIS_V1)["$defs"]["modality_key"]["enum"]
    assert list(MODALITIES) == enum
    assert all(MODALITIES[k].key == k for k in MODALITIES)


def test_presence_rule_of_70_percent_only_in_segments():
    seen = {"NOSE": {"x": 0.5, "y": 0.2}}
    def presence(observed, span_rule=True):
        hist = [seen] * observed + [None] * (100 - observed)
        return kenshi_training("KENSHI_01", hist, [(0, 100)], [], "kihon", 25.0, span_rule=span_rule).presence_s
    assert presence(70) == presence(75) == 4.0       # 70% do trecho conta o trecho inteiro
    assert presence(69) == pytest.approx(69 / 25.0)
    assert presence(75, span_rule=False) == 3.0       # no vídeo inteiro, só os frames vistos
    whole = analyze_training({"KENSHI_01": [seen] * 75 + [None] * 25}, 25.0, modality_key="kihon")
    assert whole.kenshis[0].presence_s == 3.0
    scene = random_scene(3, fps=LEGACY_FPS)
    whole = analyze_training(scene.histories, scene.fps, modality_key="kihon")
    for k in whole.kenshis:
        assert k.presence_s == pytest.approx(k.observed_frames / scene.fps)


def test_g6_fatigue_minimum_uses_the_real_fps():
    pose = {"NOSE": {"x": 0.5, "y": 0.2}, "LEFT_SHOULDER": {"x": 0.45, "y": 0.3}, "LEFT_HIP": {"x": 0.45, "y": 0.6}}
    def fatigue(n, fps):
        return kenshi_training("KENSHI_01", [pose] * n, [(0, n)], [], "kihon", fps).constancia.submetrics[
            "resistencia_fadiga"]
    assert fatigue(40, 30.0).value == 100.0                      # metades de 20 frames a 30 fps (mínimo 15)
    assert fatigue(40, 60.0) == Measurement(None, "40 frames com ombro e quadril esquerdos (mínimo 60)")
    assert fatigue(60, 60.0).value == 100.0


def test_segment_end_is_exclusive_for_repetitions():
    hist = [{"NOSE": {"x": 0.5, "y": 0.2}}] * 100
    k = kenshi_training("KENSHI_01", hist, [(0, 50)], [_strike(49), _strike(50)], "kihon", 30.0)
    assert [r.strike.impact_frame for r in k.repetitions] == [49]


def test_cadence_fit_range_is_inclusive():
    hist = [{"NOSE": {"x": 0.5, "y": 0.2}}] * 900  # 30 s
    def fit(n):
        strikes = [_strike(20 + i * 55) for i in range(n)]
        k = kenshi_training("KENSHI_01", hist, [(0, 900)], strikes, "kihon", 30.0)
        return k.cadence_cpm, k.constancia.submetrics["adequacao_cadencia"].value
    assert fit(5) == (10.0, 95.0)                   # limite inferior de kihon (10-30)
    assert fit(15) == (30.0, 95.0)                  # limite superior


def test_overall_uses_pillars_rounded_like_the_legacy():
    checked = differs = 0
    for seed in range(40):
        scene = random_scene(seed, fps=LEGACY_FPS, complete=True)
        for k in analyze_training(scene.histories, scene.fps, modality_key="kihon").kenshis:
            if k.overall is not None:
                scores = (k.movimentacao.score, k.precisao.score, k.constancia.score)
                rounded = round(sum(w * round(s, 1) for w, s in zip(tm.OVERALL_WEIGHTS, scores)), 1)
                differs += rounded != round(sum(w * s for w, s in zip(tm.OVERALL_WEIGHTS, scores)), 1)
                assert k.overall == rounded
                checked += 1
    assert checked > 40 and differs > 0   # há casos em que a ordem do arredondamento muda o resultado


def test_strike_detection_needs_ten_valid_poses(monkeypatch):
    calls = []
    monkeypatch.setattr(tm, "detect_strikes_measured", lambda h, fps, attacker_id: calls.append(attacker_id) or [])
    pose = {"NOSE": {"x": 0.5, "y": 0.2}}
    analyze_training({"KENSHI_01": [pose] * 10 + [None] * 50, "KENSHI_02": [pose] * 9 + [None] * 51}, 30.0)
    assert calls == ["KENSHI_01"]
    calls.clear()
    analyze_training({"KENSHI_01": [pose] * 19 + [None] * 41}, 60.0)   # 10 frames de 30 fps = 20 a 60 fps
    assert calls == []


def test_suggestion_sonkyo_at_either_end_and_with_the_second_kenshi(monkeypatch):
    seen = []
    def fake_bounds(initial, final):
        def bounds(primary, secondary, fps):
            seen.append((len(primary), None if secondary is None else len(secondary)))
            return SimpleNamespace(initial=initial, final=final)
        return bounds
    pose = {"NOSE": {"x": 0.5, "y": 0.2}}
    hists = {"KENSHI_01": [pose] * 30, "KENSHI_02": [pose] * 20 + [None] * 10, "KENSHI_03": [pose] * 5 + [None] * 25}
    for initial, final, expected in ((None, 25, True), (3, None, True), (None, None, False)):
        monkeypatch.setattr(tm, "detect_match_bounds", fake_bounds(initial, final))
        assert suggest_modality(hists, {}, 30, 30.0).has_sonkyo is expected
    assert seen == [(30, 30)] * 3   # os dois mais presentes, inclusive o segundo


@pytest.mark.legacy
def test_legacy_window_edges_and_70_percent_presence(legacy_training):
    # 700 frames com janelas de 10 s: a sobra de 100 frames (33% da janela) entra na janela anterior.
    for seed in range(6):
        scene = random_scene(seed, fps=30.0, n_frames=700)
        old, new = both(legacy_training, scene.histories, scene.fps)
        assert same(old, new)
    segs = tl.auto_segments([None] * 700, None, [], 700, 30.0, False)
    assert segs[-1]["end_frame"] == 700 and all(s["end_frame"] - s["start_frame"] != 100 for s in segs)
    # Trecho com exatamente 70% de poses válidas conta o trecho inteiro como presença.
    scene = random_scene(2, fps=30.0, n_frames=600, n_kenshi=2, complete=True)
    hists = copy.deepcopy(scene.histories)
    second = sorted(hists)[1]
    hists[second] = [None] * 90 + hists[second][90:]
    segs = [{"start_seconds": 0, "end_seconds": 10, "modality_key": "kihon"},
            {"start_seconds": 10, "end_seconds": 20, "modality_key": "kihon"}]
    old, new = both(legacy_training, hists, scene.fps, segments=segs)
    assert same(old, new)


# --- Falta de imagem no meio do vídeo (#272, TR1 e TR2) ------------------------------------------

def _suburi(period: int, n: int) -> list:
    ks = Kenshi(cx=0.5, cy=0.55, phases=[Phase(0, n, "suburi", period)], present=(0, n), drop_rate=0.0,
                partial_rate=0.0)
    rng = random.Random(1)
    return [pose_at(ks, f, rng) for f in range(n)]


def test_gap_is_unmeasured_time_and_its_interval_leaves_the_rhythm():
    fps, n, a, b = 30.0, 60 * 30, 20 * 30, 40 * 30
    full = _suburi(45, n)
    opened = {"K": full[:a] + [None] * (b - a) + full[b:]}
    whole = analyze_training({"K": full}, fps, "suburi").kenshis[0]
    with_gap = analyze_training(opened, fps, "suburi", gaps=[(a - 1, b)]).kenshis[0]
    without = analyze_training(opened, fps, "suburi").kenshis[0]
    assert with_gap.presence_s == without.presence_s == (n - (b - a)) / fps
    rhythm = [k.constancia.submetrics["regularidade_ritmo"].value for k in (whole, with_gap, without)]
    assert rhythm[1] == pytest.approx(rhythm[0], abs=2) and rhythm[2] < rhythm[0] - 20
    assert with_gap.cadence_cpm == pytest.approx(whole.cadence_cpm, rel=0.05)


def test_gap_does_not_count_as_presence_in_a_segment():
    """Num trecho, quem está em 70% dele leva o trecho inteiro, menos a falta."""
    fps, n, a, b = 30.0, 1200, 500, 700
    hist = {"K": _suburi(45, n)[:a] + [None] * (b - a) + _suburi(45, n)[b:]}
    seg = [Segment(0, n, "suburi", tm.MANUAL)]
    done = analyze_training(hist, fps, segments=seg, gaps=[(a - 1, b)])
    assert done.segments[0].kenshis[0].presence_s == pytest.approx(1000 / fps)
    assert done.blocks[0].frames == 1000
    assert analyze_training(hist, fps, segments=seg).segments[0].kenshis[0].presence_s == pytest.approx(1200 / fps)


def test_rhythm_without_two_whole_intervals_has_a_reason():
    fps, n = 30.0, 200
    strikes = [s.impact_frame for s in analyze_training({"K": _suburi(60, n)}, fps).strikes["K"]]
    assert len(strikes) == 3
    gap = (strikes[0] + 20, strikes[0] + 30)
    k = analyze_training({"K": _suburi(60, n)}, fps, gaps=[gap]).kenshis[0]
    rhythm = k.constancia.submetrics["regularidade_ritmo"]
    assert rhythm.value is None and "falta de imagem" in rhythm.reason and k.interval_std_s is None
