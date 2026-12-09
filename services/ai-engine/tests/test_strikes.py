"""Detecção de golpes: diferencial contra o legado (tolerância 0) e regras aprovadas em 2026-12-09."""

from __future__ import annotations

import copy
import math
import random
import sys

import pytest

np = pytest.importorskip("numpy")

from senpai_ai_engine.strikes import (  # noqa: E402
    EventSpotter,
    TemporalActionSpotter,
    Timing,
    detect_match_strikes,
    detect_match_strikes_measured,
    detect_strikes_measured,
)
from senpai_ai_engine.strikes import measured as sm  # noqa: E402

from conftest import LEGACY_ROOT  # noqa: E402

LEGACY_FPS = 1000 / 33.3  # o legado converte frames em tempo com 33,3 ms por frame


# --- Gerador: pose contínua no tempo, amostrada em qualquer fps ------------------------------

def scene(rng: random.Random, duration: float, n_strikes: int):
    """Instantes de impacto e altura final da mão de cada golpe."""
    times = sorted(rng.uniform(1.0, duration - 1.0) for _ in range(n_strikes))
    kept = []
    for t in times:
        if not kept or t - kept[-1][0] > 1.6:
            kept.append((t, rng.choice([0.25, 0.45, 0.46, 0.56, 0.66])))
    return kept


def wrist_at(t: float, strikes, idle_amp: float) -> tuple[float, float, float]:
    """Pulso (x, y) e afastamento do cotovelo.

    A mão vai devagar até a altura do alvo e o corte é um movimento horizontal rápido nessa
    altura, acelerando até o impacto. Assim o tipo do golpe não depende da fase de amostragem.
    """
    x, y = 0.45 + idle_amp * math.sin(7 * t), 0.55 + idle_amp * math.cos(5 * t)
    elbow_dx = 0.05
    for impact, target in strikes:
        dt = t - impact
        if -0.70 <= dt < -0.10:            # aproximação lenta da altura do alvo
            y = 0.55 + (target - 0.55) * (dt + 0.70) / 0.60
            x = 0.45
        elif -0.10 <= dt <= 0.0:           # corte rápido, acelerando
            y = target
            x = 0.45 + 0.25 * ((dt + 0.10) / 0.10) ** 2
        elif 0.0 < dt <= 0.60:             # volta lenta à guarda
            y = target + (0.55 - target) * dt / 0.60
            x = 0.70 - 0.25 * dt / 0.60
        if -0.10 <= dt <= 0.05 and target == 0.46:
            elbow_dx = 0.20                # golpe lateral (DO)
    return x, y, elbow_dx


def history(rng: random.Random, fps: float, duration: float, strikes, idle_amp=0.002,
            missing=0.0, elbow=True, incomplete=0.0):
    out = []
    for f in range(int(duration * fps)):
        t = f / fps
        r = rng.random()
        if r < missing / 2:
            out.append(None)
            continue
        if r < missing:
            out.append({} if rng.random() < 0.5 else {"RIGHT_SHOULDER": {"x": 0.5, "y": 0.4}})
            continue
        x, y, elbow_dx = wrist_at(t, strikes, idle_amp)
        lm = {
            "RIGHT_WRIST": {"x": x, "y": y},
            "LEFT_WRIST": {"x": x - 0.03, "y": y + 0.01},
            "RIGHT_SHOULDER": {"x": 0.48, "y": 0.40},
            "RIGHT_HIP": {"x": 0.49, "y": 0.60},
        }
        if elbow:
            lm["RIGHT_ELBOW"] = {"x": x - elbow_dx, "y": y + 0.1}
        if rng.random() < incomplete:
            lm.pop(rng.choice(["RIGHT_SHOULDER", "RIGHT_HIP", "RIGHT_ELBOW", "RIGHT_WRIST"]), None)
        out.append(lm)
    return out


@pytest.fixture(scope="module")
def legacy_spotting():
    if str(LEGACY_ROOT) not in sys.path:
        sys.path.insert(0, str(LEGACY_ROOT))
    from src.analytics.event_spotter import EventSpotter as LegacySpotter  # type: ignore[import-not-found]
    from src.analytics.multimodal_yuko_datotsu import (  # type: ignore[import-not-found]
        TemporalActionSpotter as LegacyAction,
    )

    return LegacySpotter, LegacyAction


def legacy_match(LegacySpotter, aka, shiro, fps, start, end):
    """Oráculo: transcrição literal de legacy/streamlit/src/pipeline.py:512-544."""
    spotter = LegacySpotter()
    all_raw_strikes = []
    aka_strikes = spotter.detect_strikes(aka, fps=fps, start_bound_frame=start, end_bound_frame=end,
                                         attacker_id="KENSHI_AKA", attacker_name="Kenshi Aka (Vermelho)",
                                         filter_out_of_bounds=True)
    all_raw_strikes.extend(aka_strikes)
    if len([p for p in shiro if p]) >= 15:
        shiro_strikes = spotter.detect_strikes(shiro, fps=fps, start_bound_frame=start, end_bound_frame=end,
                                               attacker_id="KENSHI_SHIRO", attacker_name="Kenshi Shiro (Branco)",
                                               filter_out_of_bounds=True)
        for s_ev in shiro_strikes:
            if not any(abs(s_ev.impact_frame - a_ev.impact_frame) < 16 for a_ev in all_raw_strikes):
                all_raw_strikes.append(s_ev)
    all_raw_strikes.sort(key=lambda ev: ev.impact_frame)
    return all_raw_strikes


def as_dicts(events):
    return [(e.to_dict(), e.fps) for e in events]


# --- Diferencial --------------------------------------------------------------------------

@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(60))
def test_event_spotter_matches_legacy(legacy_spotting, seed):
    LegacySpotter, _ = legacy_spotting
    rng = random.Random(seed)
    dur = rng.uniform(4, 20)
    hist = history(rng, LEGACY_FPS, dur, scene(rng, dur, rng.randint(0, 8)),
                   idle_amp=rng.choice([0.0, 0.002, 0.01]), missing=rng.choice([0.0, 0.05, 0.3]),
                   elbow=rng.random() < 0.7, incomplete=rng.choice([0.0, 0.2]))
    n = len(hist)
    kwargs = {
        "fps": rng.choice([25.0, 30.0, 60.0]),
        "start_bound_frame": rng.randint(0, n // 3),
        "end_bound_frame": rng.choice([None, rng.randint(n // 2, max(n // 2, n - 1))]),
        "attacker_id": rng.choice(["KENSHI_AKA", "KENSHI_SHIRO"]),
        "filter_out_of_bounds": rng.random() < 0.8,
    }
    params = rng.choice([{}, {"velocity_threshold": 0.01, "min_event_gap_frames": 10}])
    old = LegacySpotter(**params).detect_strikes(copy.deepcopy(hist), **kwargs)
    new = EventSpotter(**params).detect_strikes(hist, **kwargs)
    assert as_dicts(new) == as_dicts(old)
    for e in new:
        assert e.timestamp == e.timestamp_impact


@pytest.mark.legacy
def test_event_spotter_edge_cases(legacy_spotting):
    LegacySpotter, _ = legacy_spotting
    still = [{"RIGHT_WRIST": {"x": 0.5, "y": 0.5}}] * 40
    cases = [[], [None] * 9, [None] * 40, still,
             [{"RIGHT_WRIST": {"x": 0.5 + 0.03 * (i % 2), "y": 0.5}} for i in range(40)],  # sem ombro: MEN
             [{"RIGHT_WRIST": {"x": 0.5 + 0.03 * (i % 2), "y": 0.7}, "RIGHT_SHOULDER": {"x": 0.5, "y": 0.4},
               "RIGHT_HIP": {"x": 0.5, "y": 0.6}} for i in range(40)]]
    for hist in cases:
        for params in ({}, {"velocity_threshold": 0.001, "min_event_gap_frames": 3}):
            assert as_dicts(EventSpotter(**params).detect_strikes(hist)) == \
                as_dicts(LegacySpotter(**params).detect_strikes(copy.deepcopy(hist)))
    # Esperas curtas entre golpes. Com espera 0 o laço do legado não avança (achado S9), por isso
    # o valor não é testado; o pipeline usa sempre 35.
    rng = random.Random(3)
    hist = history(rng, LEGACY_FPS, 8, [(2.0, 0.5), (2.4, 0.5), (5.0, 0.5)])
    for gap in (1, 5):
        assert as_dicts(EventSpotter(min_event_gap_frames=gap).detect_strikes(hist)) == \
            as_dicts(LegacySpotter(min_event_gap_frames=gap).detect_strikes(copy.deepcopy(hist)))


@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(20))
def test_action_spotter_matches_legacy(legacy_spotting, seed):
    _, LegacyAction = legacy_spotting
    rng = random.Random(100 + seed)
    for _ in range(50):
        seq = []
        for _ in range(rng.randint(0, 32)):
            if rng.random() < 0.1:
                seq.append(None)
                continue
            lm = {}
            if rng.random() < 0.8:
                lm["RIGHT_WRIST"] = {"x": rng.uniform(0.4, 0.6), "y": rng.uniform(0.3, 0.7)}
            if rng.random() < 0.5:
                lm["LEFT_WRIST"] = {"x": rng.uniform(0.4, 0.6), "y": rng.uniform(0.3, 0.7)}
            if rng.random() < 0.05:
                lm["RIGHT_WRIST"] = {"y": 0.5}
            seq.append(lm)
        if rng.random() < 0.5:  # movimentos lentos: guarda e seme
            for lm in seq:
                if lm and "RIGHT_WRIST" in lm and "x" in lm["RIGHT_WRIST"]:
                    lm["RIGHT_WRIST"]["x"] = 0.5 + rng.uniform(0, 0.012)
        kwargs = {
            "strike_type_hint": rng.choice([None, "MEN", "KOTE", "DO", "TSUKI", "kote-men", "OUTRO"]),
            "is_counterattack": rng.random() < 0.2,
            "maai_distance": rng.choice([None, 0.1, 0.3]),
        }
        assert TemporalActionSpotter().classify_sequence(seq, **kwargs) == \
            LegacyAction().classify_sequence(copy.deepcopy(seq), **kwargs)


@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(30))
def test_match_matches_pipeline(legacy_spotting, seed):
    LegacySpotter, _ = legacy_spotting
    rng = random.Random(200 + seed)
    dur = rng.uniform(6, 20)
    aka_s = scene(rng, dur, rng.randint(0, 6))
    shiro_s = scene(rng, dur, rng.randint(0, 6))
    if rng.random() < 0.5 and aka_s:  # golpe quase simultâneo (aiuchi)
        shiro_s = sorted(shiro_s + [(aka_s[0][0] + rng.uniform(-0.3, 0.3), 0.3)])
    aka = history(rng, LEGACY_FPS, dur, aka_s, missing=0.05)
    shiro = history(rng, LEGACY_FPS, dur, shiro_s, missing=rng.choice([0.05, 0.99]))
    n = len(aka)
    start, end = rng.randint(0, n // 4), rng.randint(n // 2, n - 1)
    new = detect_match_strikes(aka, shiro, 30.0, start, end)
    old = legacy_match(LegacySpotter, copy.deepcopy(aka), copy.deepcopy(shiro), 30.0, start, end)
    assert as_dicts(new) == as_dicts(old)


# --- Regras aprovadas em 2026-12-09 ---------------------------------------------------------

def _key(e):
    return (e.start_frame, e.impact_frame, e.end_frame)


@pytest.mark.parametrize("seed", range(40))
def test_measured_equals_legacy_at_legacy_fps(seed):
    """Com fps = 1000/33,3 e pontos completos, a detecção é a mesma do legado (S1, S2 neutros)."""
    rng = random.Random(300 + seed)
    dur = rng.uniform(4, 20)
    hist = history(rng, LEGACY_FPS, dur, scene(rng, dur, rng.randint(0, 8)), missing=rng.choice([0.0, 0.05]))
    n = len(hist)
    start, end = rng.randint(0, n // 3), rng.randint(n // 2, n - 1)
    old = EventSpotter().detect_strikes(hist, fps=LEGACY_FPS, start_bound_frame=start, end_bound_frame=end)
    new = detect_strikes_measured(hist, LEGACY_FPS, start, end)
    assert [_key(e) for e in new] == [_key(e) for e in old]
    assert [e.strike_type for e in new] == [e.type for e in old]
    assert all(e.within_bounds and e.action.rule == "ATTACK" for e in new)


@pytest.mark.parametrize("seed", range(20))
def test_measured_same_strikes_at_any_fps(seed):
    """S1: o mesmo movimento amostrado em 25, 30 e 60 fps dá os mesmos golpes, no mesmo instante."""
    rng = random.Random(400 + seed)
    dur = rng.uniform(6, 16)
    strikes = scene(rng, dur, rng.randint(1, 6))
    found = {}
    for fps in (25.0, LEGACY_FPS, 60.0):
        hist = history(random.Random(seed), fps, dur, strikes)
        found[fps] = detect_strikes_measured(hist, fps)
    ref = found[LEGACY_FPS]
    assert len(ref) == len(strikes)
    for fps, events in found.items():
        assert [e.strike_type for e in events] == [e.strike_type for e in ref]
        for e, (t, _) in zip(events, strikes):
            assert abs(e.impact_ms / 1000 - t) <= 1.5 / fps + 1e-9


def test_legacy_misses_strikes_at_60fps():
    """Achado S1: o mesmo corte (0,25 em 200 ms) a 30 fps é golpe; a 60 fps o legado não vê nada."""
    def cut_history(fps):
        hist = []
        for f in range(int(6 * fps)):
            t = f / fps
            x = 0.45
            for impact in (2.0, 4.0):
                if -0.2 <= t - impact <= 0.0:
                    x = 0.45 + 0.25 * (t - impact + 0.2) / 0.2
                elif 0.0 < t - impact <= 1.0:  # volta lenta
                    x = 0.70 - 0.25 * (t - impact)
            hist.append({"RIGHT_WRIST": {"x": x, "y": 0.25}, "RIGHT_SHOULDER": {"y": 0.4}, "RIGHT_HIP": {"y": 0.6}})
        return hist

    assert len(EventSpotter().detect_strikes(cut_history(LEGACY_FPS), fps=30.0)) == 2
    assert EventSpotter().detect_strikes(cut_history(60.0), fps=60.0) == []
    assert len(detect_strikes_measured(cut_history(60.0), 60.0)) == 2
    assert len(detect_strikes_measured(cut_history(LEGACY_FPS), LEGACY_FPS)) == 2


def test_timing_conversion():
    t = Timing.for_fps(LEGACY_FPS)
    assert t.displacement_scale == 1.0
    assert [t.frames(n) for n in (5, 10, 15, 16, 25, 35)] == [5, 10, 15, 16, 25, 35]
    t60 = Timing.for_fps(60.0)
    assert t60.frames(35) == 70 and t60.displacement(0.025) == pytest.approx(0.025 * 1000 / 60 / 33.3)
    assert Timing.for_fps(1.0).frames(5) == 1
    with pytest.raises(ValueError):
        Timing.for_fps(0)


@pytest.mark.parametrize(
    "lm,expected",
    [
        (None, (None, "sem_pose_no_impacto")),
        ({"RIGHT_SHOULDER": {"y": 0.4}, "RIGHT_HIP": {"y": 0.6}}, (None, "sem_pulso")),
        ({"RIGHT_WRIST": {"x": 0.5, "y": 0.5}, "RIGHT_HIP": {"y": 0.6}}, (None, "sem_ombro")),
        ({"RIGHT_WRIST": {"x": 0.5, "y": 0.5}, "RIGHT_SHOULDER": {"y": 0.4}}, (None, "sem_quadril")),
        ({"RIGHT_WRIST": {"x": 0.5, "y": 0.3}, "RIGHT_SHOULDER": {"y": 0.4}, "RIGHT_HIP": {"y": 0.6}}, ("MEN", None)),
        ({"RIGHT_WRIST": {"x": 0.5, "y": 0.5}, "RIGHT_SHOULDER": {"y": 0.4}, "RIGHT_HIP": {"y": 0.6}},
         (None, "sem_cotovelo")),
        ({"RIGHT_WRIST": {"x": 0.5, "y": 0.5}, "RIGHT_SHOULDER": {"y": 0.4}, "RIGHT_HIP": {"y": 0.6},
          "RIGHT_ELBOW": {"y": 0.6}}, (None, "sem_cotovelo")),
        ({"RIGHT_WRIST": {"x": 0.5, "y": 0.5}, "RIGHT_SHOULDER": {"y": 0.4}, "RIGHT_HIP": {"y": 0.6},
          "RIGHT_ELBOW": {"x": 0.3}}, ("DO", None)),
        ({"RIGHT_WRIST": {"x": 0.5, "y": 0.55}, "RIGHT_SHOULDER": {"y": 0.4}, "RIGHT_HIP": {"y": 0.6},
          "RIGHT_ELBOW": {"x": 0.45}}, ("KOTE", None)),
        ({"RIGHT_WRIST": {"x": 0.5, "y": 0.45}, "RIGHT_SHOULDER": {"y": 0.4}, "RIGHT_HIP": {"y": 0.6},
          "RIGHT_ELBOW": {"x": 0.45}}, ("TSUKI", None)),
        ({"RIGHT_WRIST": {"x": 0.5, "y": 0.7}, "RIGHT_SHOULDER": {"y": 0.4}, "RIGHT_HIP": {"y": 0.6}}, ("KOTE", None)),
    ],
)
def test_classify_technique_without_default(lm, expected):
    """S2: sem os pontos necessários, o tipo é indeterminado (o legado devolveria MEN)."""
    assert sm.classify_technique(lm) == expected


def test_type_undetermined_in_detection():
    rng = random.Random(5)
    hist = history(rng, LEGACY_FPS, 6, [(3.0, 0.5)], elbow=False)
    legacy = EventSpotter().detect_strikes(hist, fps=LEGACY_FPS)
    new = detect_strikes_measured(hist, LEGACY_FPS)
    assert [_key(e) for e in new] == [_key(e) for e in legacy]
    assert legacy[0].type in ("KOTE", "TSUKI")  # sem cotovelo o legado não chega a DO
    assert new[0].strike_type is None and new[0].type_reason == "sem_cotovelo"


def test_action_check_rules():
    t = Timing.for_fps(LEGACY_FPS)
    still = [{"RIGHT_WRIST": {"x": 0.5, "y": 0.5}}] * 10
    assert sm.check_action(still[:4], t) == sm.ActionCheck("INSUFFICIENT_FRAMES", 0.0, False)
    assert sm.check_action(still, t).rule == "IDLE_KAMAE" and sm.check_action(still, t).suppress
    assert sm.check_action([None] * 10, t).max_wrist_velocity == 0.0
    seme = [{"LEFT_WRIST": {"x": 0.5 + 0.007 * i, "y": 0.5}} for i in range(10)]
    assert sm.check_action(seme, t).rule == "SEME_ADVANCE"
    attack = [{"RIGHT_WRIST": {"x": 0.5 + 0.02 * i, "y": 0.5}} for i in range(10)]
    assert sm.check_action(attack, t) == sm.ActionCheck("ATTACK", pytest.approx(0.02), False)
    assert sm.check_action([{"RIGHT_WRIST": {"y": 0.5}}] * 10, t).max_wrist_velocity == 0.0


@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(40))
def test_measured_suppression_matches_legacy_branches(legacy_spotting, seed):
    """Guarda, seme, pico abaixo do limiar físico e janela curta: mesmo resultado do legado."""
    LegacySpotter, _ = legacy_spotting
    rng = random.Random(500 + seed)
    hist = []
    for f in range(rng.randint(10, 120)):
        if rng.random() < 0.1:
            hist.append(None)
            continue
        step = rng.choice([0.0, 0.004, 0.008, 0.02, 0.03])
        hist.append({"RIGHT_WRIST": {"x": 0.5 + step * (f % 3), "y": 0.5},
                     "RIGHT_SHOULDER": {"y": 0.4}, "RIGHT_HIP": {"y": 0.6}, "RIGHT_ELBOW": {"x": 0.45}})
    old = LegacySpotter().detect_strikes(copy.deepcopy(hist), fps=LEGACY_FPS)
    new = detect_strikes_measured(hist, LEGACY_FPS)
    assert [_key(e) for e in new] == [_key(e) for e in old]


def test_measured_short_and_static_histories():
    assert detect_strikes_measured([None] * 5, LEGACY_FPS) == []
    assert detect_strikes_measured([None] * 40, LEGACY_FPS) == []
    still = [{"RIGHT_WRIST": {"x": 0.5 + 0.001 * (i % 2), "y": 0.5}} for i in range(40)]
    assert detect_strikes_measured(still, LEGACY_FPS) == []
    # fps baixo: a janela do filtro fica com menos de 5 frames e o candidato é mantido.
    rng = random.Random(8)
    low = history(rng, 5.0, 10, [(5.0, 0.3)])
    events = detect_strikes_measured(low, 5.0)
    assert events and events[0].action.rule == "INSUFFICIENT_FRAMES"
    # Golpe fora dos limites da luta é descartado.
    hist = history(rng, LEGACY_FPS, 6, [(3.0, 0.3)])
    assert detect_strikes_measured(hist, LEGACY_FPS, start_bound=len(hist) - 2) == []


def test_simultaneous_strikes_are_kept_and_marked():
    """S7: golpes de Aka e Shiro a menos de ~533 ms ficam os dois, marcados (o legado descarta Shiro)."""
    rng = random.Random(6)
    aka = history(rng, LEGACY_FPS, 10, [(3.0, 0.3), (7.0, 0.3)])
    shiro = history(rng, LEGACY_FPS, 10, [(3.2, 0.62), (5.0, 0.3)])
    n = len(aka)
    legacy = detect_match_strikes(aka, shiro, 30.0, 0, n - 1)
    new = detect_match_strikes_measured(aka, shiro, LEGACY_FPS, 0, n - 1)
    assert [(e.attacker_id, e.impact_frame) for e in legacy] == \
        [(e.attacker_id, e.impact_frame) for e in new if not e.simultaneous or e.attacker_id == "KENSHI_AKA"]
    sim = [e for e in new if e.simultaneous]
    assert {e.attacker_id for e in sim} == {"KENSHI_AKA", "KENSHI_SHIRO"}
    assert len(new) == len(legacy) + 1
    assert [e.impact_frame for e in new] == sorted(e.impact_frame for e in new)
    # Shiro com poucas poses não é analisado (15 frames de 30 fps).
    assert all(e.attacker_id == "KENSHI_AKA" for e in
               detect_match_strikes_measured(aka, [None] * n, LEGACY_FPS, 0, n - 1))


@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(20))
def test_suppression_with_low_threshold_matches_legacy(legacy_spotting, seed):
    """S10: com o limiar padrão o filtro nunca suprime; abaixo de 0,010 ele age, igual ao legado."""
    LegacySpotter, _ = legacy_spotting
    rng = random.Random(600 + seed)
    hist, x = [], 0.5
    top = rng.choice([0.004, 0.009, 0.014])
    for _ in range(240):  # só movimentos lentos: guarda e seme
        x += rng.uniform(-top, top)
        hist.append(None if rng.random() < 0.05 else {"RIGHT_WRIST": {"x": x, "y": 0.55}})
    params = {"velocity_threshold": rng.choice([0.002, 0.004, 0.008])}
    old = LegacySpotter(**params).detect_strikes(copy.deepcopy(hist))
    new = EventSpotter(**params).detect_strikes(hist)
    assert as_dicts(new) == as_dicts(old)


@pytest.mark.legacy
def test_peak_below_floor_matches_legacy(legacy_spotting):
    """Disparo perto do limiar (>= 85%) sem pico acima do piso físico: o candidato é ignorado."""
    LegacySpotter, _ = legacy_spotting
    x, hist = 0.3, []
    for f in range(120):
        x += 0.022 if 10 <= f <= 12 else 0.1 if f == 80 else 0.0005
        hist.append({"RIGHT_WRIST": {"x": x, "y": 0.3}, "RIGHT_SHOULDER": {"y": 0.4}, "RIGHT_HIP": {"y": 0.6}})
    old = LegacySpotter().detect_strikes(copy.deepcopy(hist), fps=LEGACY_FPS)
    new = detect_strikes_measured(hist, LEGACY_FPS)
    assert [_key(e) for e in new] == [_key(e) for e in old] and len(new) == 1
    assert new[0].impact_frame == 80
    assert as_dicts(EventSpotter().detect_strikes(hist, fps=LEGACY_FPS)) == as_dicts(old)


def test_match_without_shiro_poses():
    rng = random.Random(10)
    aka = history(rng, LEGACY_FPS, 6, [(3.0, 0.25)])
    n = len(aka)
    assert [e.attacker_id for e in detect_match_strikes(aka, [None] * n, 30.0, 0, n - 1)] == ["KENSHI_AKA"]


# --- Limiares: amostragem concentrada perto de cada constante -------------------------------

def _velocity_band_history(rng):
    """Passos do pulso perto do piso físico (0,025), do gatilho (85%) e do teto adaptativo (65%).

    Na segunda variante, quase todos os movimentos rápidos têm velocidade parecida com a máxima:
    é quando o teto ``0,65 x máximo`` define o limiar.
    """
    x, hist = 0.3, []
    flat = rng.random() < 0.5
    for _ in range(rng.randint(60, 200)):
        r = rng.random()
        if flat:
            step = 0.0 if r < 0.7 else rng.uniform(0.024, 0.030) if r < 0.9 else rng.uniform(0.04, 0.05)
        else:
            step = rng.uniform(0.0, 0.002) if r < 0.6 else rng.uniform(0.018, 0.034) if r < 0.93 else rng.uniform(0.03, 0.09)
        x += step if rng.random() < 0.5 else -step
        hist.append({"RIGHT_WRIST": {"x": x, "y": 0.3}, "RIGHT_SHOULDER": {"y": 0.4}, "RIGHT_HIP": {"y": 0.6}})
    return hist


@pytest.mark.legacy
@pytest.mark.parametrize("seed", range(150))
def test_velocity_bands_match_legacy(legacy_spotting, seed):
    LegacySpotter, _ = legacy_spotting
    hist = _velocity_band_history(random.Random(700 + seed))
    old = LegacySpotter().detect_strikes(copy.deepcopy(hist), fps=LEGACY_FPS)
    assert as_dicts(EventSpotter().detect_strikes(hist, fps=LEGACY_FPS)) == as_dicts(old)
    assert [_key(e) for e in detect_strikes_measured(hist, LEGACY_FPS)] == [_key(e) for e in old]


@pytest.mark.legacy
def test_technique_bands_match_legacy(legacy_spotting):
    """Com todos os pontos, o tipo é o do legado, inclusive perto de 0,15 (DO) e do meio do tronco."""
    LegacySpotter, _ = legacy_spotting
    rng = random.Random(800)
    legacy = LegacySpotter()
    for _ in range(5000):
        sh, hip = rng.uniform(0.3, 0.45), rng.uniform(0.55, 0.7)
        lm = {"RIGHT_WRIST": {"x": 0.5, "y": rng.uniform(0.25, 0.75)}, "RIGHT_SHOULDER": {"y": sh},
              "RIGHT_HIP": {"y": hip}, "RIGHT_ELBOW": {"x": 0.5 + rng.choice([-1, 1]) * rng.uniform(0.12, 0.18)}}
        assert sm.classify_technique(lm)[0] == legacy._classify_technique([lm], 0, 0)


def _cut_at(frames, n):
    """Histórico com cortes cujo impacto cai exatamente nos frames dados."""
    hist = []
    for f in range(n):
        x = 0.45
        for imp in frames:
            if imp - 3 <= f <= imp:
                x = 0.45 + 0.25 * ((f - imp + 3) / 3) ** 2
            elif imp < f <= imp + 30:
                x = 0.70 - 0.25 * (f - imp) / 30
        hist.append({"RIGHT_WRIST": {"x": x, "y": 0.25}, "RIGHT_SHOULDER": {"y": 0.4}, "RIGHT_HIP": {"y": 0.6}})
    return hist


@pytest.mark.parametrize("offset", range(10, 22))
def test_simultaneous_window_boundary(offset):
    """S7: a menos de 16 frames (~533 ms) os dois golpes ficam marcados; o legado descarta Shiro."""
    aka, shiro = _cut_at([60], 150), _cut_at([60 + offset], 150)
    new = detect_match_strikes_measured(aka, shiro, LEGACY_FPS, 0, 149)
    assert [(e.attacker_id, e.impact_frame) for e in new] == [("KENSHI_AKA", 60), ("KENSHI_SHIRO", 60 + offset)]
    assert all(e.simultaneous == (offset < 16) for e in new)
    legacy = detect_match_strikes(aka, shiro, 30.0, 0, 149)
    assert len(legacy) == (1 if offset < 16 else 2)
