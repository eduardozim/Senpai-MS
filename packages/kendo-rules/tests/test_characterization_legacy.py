"""Testes diferenciais: o pacote novo deve produzir exatamente o mesmo resultado que o legado.

Tolerância: zero. As regras foram portadas com a mesma aritmética e ordem de operações,
então as saídas (inclusive floats) devem ser idênticas.
"""

from __future__ import annotations

import copy
import itertools
import random

import pytest

import senpai_kendo_rules as kr

pytestmark = pytest.mark.legacy

PILLAR_GRID = [0.0, 0.199, 0.2, 0.3, 0.4, 0.76, 1.0]
HASUJI_GRID = [None, 0.39, 0.4, 0.76]
STRIKES = ["MEN", "kote ", "DO", "TSUKI", "XYZ", None, ""]


def _configs(real_profiles):
    """Perfis reais + perfil de reserva + variações que exercitam cada ramo."""
    configs = {f"real:{k}": v for k, v in real_profiles.items()}
    configs["fallback:normal"] = kr.FALLBACK_PROFILES["normal"]
    configs["vazio"] = {}
    normal = real_profiles["normal"]
    configs["lenient"] = {**normal, "pilares_eliminatorios": list(kr.LENIENT_ELIMINATORY_PILLARS)}
    configs["sem_eliminatorios"] = {**normal, "pilares_eliminatorios": []}
    configs["sem_por_golpe"] = {k: v for k, v in normal.items() if k != "weights_by_strike_type"}
    return configs


def _engine_for(legacy_calibrator, profile):
    """CalibrationEngine do legado apontado para um perfil em memória (sem ler/gravar arquivo)."""
    engine = legacy_calibrator.CalibrationEngine.__new__(legacy_calibrator.CalibrationEngine)
    engine.drift_detector = None
    engine.profiles = {"p": copy.deepcopy(profile)}
    engine.set_profile("p")
    return engine


def test_constants_match_legacy(legacy_modules):
    cal, math_cal = legacy_modules
    assert kr.DEFAULT_GLOBAL_WEIGHTS == cal.DEFAULT_GLOBAL_WEIGHTS
    assert kr.HASUJI_BLEND == cal.HASUJI_BLEND
    assert list(kr.FIK_STRICT_ELIMINATORY_PILLARS) == cal.FIK_STRICT_ELIMINATORY_PILLARS
    assert list(kr.LENIENT_ELIMINATORY_PILLARS) == cal.LENIENT_ELIMINATORY_PILLARS
    assert list(kr.DEFAULT_ELIMINATORY_PILLARS) == cal.DEFAULT_ELIMINATORY_PILLARS
    assert kr.DEFAULT_WEIGHTS_BY_STRIKE_TYPE == math_cal.DEFAULT_WEIGHTS_BY_STRIKE_TYPE


def test_decide_strike_grid_equivalence(legacy_modules, real_profiles):
    cal, _ = legacy_modules
    checked = 0
    for name, config in _configs(real_profiles).items():
        for t, f, p, z in itertools.product(PILLAR_GRID, repeat=4):
            for h, ku, st in itertools.product(HASUJI_GRID, (False, True), STRIKES):
                old = cal.decide_strike(t, f, p, z, config, strike_type=st, hasuji_score=h, is_ku_totsu=ku)
                new = kr.decide_strike(t, f, p, z, config, strike_type=st, hasuji_score=h, is_ku_totsu=ku)
                assert new == old, (name, t, f, p, z, h, ku, st)
                checked += 1
    assert checked > 100_000


def test_decide_strike_random_equivalence(legacy_modules, real_profiles):
    """Amostras aleatórias com peso extra nos limiares reais dos perfis (±1e-9)."""
    cal, _ = legacy_modules
    rng = random.Random(20261208)
    thresholds = set()
    for prof in real_profiles.values():
        thresholds.add(prof.get("min_total_score", 0.65))
        thresholds.update(prof.get("sub_thresholds", {}).values())
    edges = sorted({v + d for v in thresholds for d in (-1e-9, 0.0, 1e-9)})

    def sample():
        return rng.choice(edges) if rng.random() < 0.5 else rng.random()

    configs = list(_configs(real_profiles).values())
    for _ in range(50_000):
        config = rng.choice(configs)
        args = (sample(), sample(), sample(), sample())
        h = None if rng.random() < 0.2 else sample()
        ku = rng.random() < 0.1
        st = rng.choice(STRIKES)
        old = cal.decide_strike(*args, config, strike_type=st, hasuji_score=h, is_ku_totsu=ku)
        new = kr.decide_strike(*args, config, strike_type=st, hasuji_score=h, is_ku_totsu=ku)
        assert new == old


def test_evaluate_strike_equivalence(legacy_modules, real_profiles):
    cal, _ = legacy_modules
    rng = random.Random(7)
    for name, config in _configs(real_profiles).items():
        engine = _engine_for(cal, config)
        for _ in range(3_000):
            t, f, p, z = (rng.random() for _ in range(4))
            h = None if rng.random() < 0.3 else rng.random()
            seme = None if rng.random() < 0.3 else rng.random()
            ku = rng.random() < 0.1
            st = rng.choice(STRIKES)
            old = engine.evaluate_strike(t, f, p, z, strike_type=st, hasuji_score=h, seme_score=seme, is_ku_totsu=ku)
            new = kr.evaluate_strike(config, t, f, p, z, strike_type=st, hasuji_score=h, seme_score=seme, is_ku_totsu=ku)
            assert new == old, name


def test_platt_equivalence(legacy_modules, real_profiles):
    cal, math_cal = legacy_modules
    for config in _configs(real_profiles).values():
        engine = _engine_for(cal, config)
        params = kr.platt_for_profile(config)
        assert params.a == engine.platt_calibrator.a
        assert params.b == engine.platt_calibrator.b
        assert params.to_dict() == engine.platt_calibrator.to_dict()
        for s in [-10.0, -1.0, 0.0, 0.3, 0.65, 0.74, 0.9, 1.0, 10.0]:
            assert kr.predict_proba(params, s) == engine.platt_calibrator.predict_proba(s)
    legacy_default = math_cal.ProbabilisticPlattCalibrator()
    assert (kr.PlattParams().a, kr.PlattParams().b) == (legacy_default.a, legacy_default.b)


@pytest.mark.parametrize("strike_type", [None, "MEN", " tsuki", "NOVO"])
@pytest.mark.parametrize(
    "sliders",
    [(0.72, 4, 3, 2, 1), (0.6049, 1, 1, 1, 1), (0.8, 0, 0, 0, 0), (0.7, 0.333, 0.333, 0.333, 0.001)],
)
@pytest.mark.parametrize("drop_by_strike", [False, True])
def test_custom_weights_equivalence(legacy_modules, real_profiles, sliders, strike_type, drop_by_strike):
    cal, _ = legacy_modules
    profile = copy.deepcopy(real_profiles["normal"])
    if drop_by_strike:
        profile.pop("weights_by_strike_type")
    engine = _engine_for(cal, profile)
    params_before = kr.platt_for_profile(profile)
    engine.update_custom_settings(*sliders, strike_type=strike_type)
    new_profile, new_params = kr.normalize_custom_weights(profile, params_before, *sliders, strike_type=strike_type)
    assert new_profile == engine.active_config
    assert (new_params.a, new_params.b) == (engine.platt_calibrator.a, engine.platt_calibrator.b)
    # depois do ajuste, a avaliação também coincide
    old = engine.evaluate_strike(0.7, 0.6, 0.5, 0.4, strike_type=strike_type or "MEN", hasuji_score=0.8)
    new = kr.evaluate_strike(new_profile, 0.7, 0.6, 0.5, 0.4, strike_type=strike_type or "MEN", hasuji_score=0.8, platt=new_params)
    assert new == old


@pytest.mark.parametrize("name", ["normal", "rigido", "inexistente"])
def test_select_profile_equivalence(legacy_modules, real_profiles, name):
    cal, _ = legacy_modules
    engine = cal.CalibrationEngine.__new__(cal.CalibrationEngine)
    engine.profiles = copy.deepcopy(real_profiles)
    engine.set_profile(name)
    key, profile = kr.select_profile(real_profiles, name)
    assert key == engine.current_profile_key
    assert profile == engine.active_config


def test_fallback_profile_equivalence(legacy_modules, tmp_path):
    cal, _ = legacy_modules
    engine = cal.CalibrationEngine.__new__(cal.CalibrationEngine)
    engine.config_path = str(tmp_path / "nao_existe.json")
    assert engine._load_profiles() == kr.FALLBACK_PROFILES
