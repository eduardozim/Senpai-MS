"""Regras aprovadas em 2026-12-08: veredito com medição explícita (#15, #16) e governança de perfis (#17)."""

from __future__ import annotations

import copy
import random

import pytest

import senpai_kendo_rules as kr

PROFILE = {
    "name": "Teste",
    "min_total_score": 0.70,
    "weights": {"target_impact": 0.4, "fumikomi_sync": 0.25, "posture": 0.2, "zanshin": 0.15},
    "sub_thresholds": {"target_impact": 0.4, "fumikomi_sync": 0.3, "posture": 0.3, "zanshin": 0.2, "hasuji": 0.4},
    "platt_scaling": {"a": 12.0, "b": -8.4},
}
GOOD = {"target_score": 0.9, "fumikomi_score": 0.9, "posture_score": 0.9, "zanshin_score": 0.9, "hasuji_score": 0.9}


def ev(**kw):
    args = {**GOOD, **kw}
    return kr.evaluate_measured_strike(PROFILE, **args)


# --- #15: pilar não medido nunca vira válido ---------------------------------------

def test_all_measured_good_is_valid_with_probability():
    res = ev()
    assert res["status"] == kr.VALIDO and res["is_valid"] is True
    assert res["unmeasured"] == [] and res["failed"] == []
    assert 0 < res["probability"] < 1 and res["total_score"] == pytest.approx(0.9)


def test_all_measured_low_total_is_invalid():
    res = ev(target_score=0.45, fumikomi_score=0.45, posture_score=0.45, zanshin_score=0.45, hasuji_score=0.45)
    assert res["status"] == kr.INVALIDO and res["failed"] == []


@pytest.mark.parametrize("pillar", ["target_score", "fumikomi_score", "posture_score", "zanshin_score"])
def test_any_unmeasured_pillar_makes_good_strike_inconclusive(pillar):
    res = ev(**{pillar: None})
    assert res["status"] == kr.INCONCLUSIVO and res["is_valid"] is False
    assert res["total_score"] is None and res["probability"] is None
    assert len(res["unmeasured"]) == 1


# --- Adendo 2026-12-09 (M1): Hasuji opcional -------------------------------------------

def test_hasuji_is_optional_and_listed_as_unmeasured():
    assert kr.REQUIRED_PILLARS == ("target_impact", "fumikomi_sync", "posture", "zanshin")
    assert kr.OPTIONAL_PILLARS == ("hasuji",)
    res = ev(hasuji_score=None)
    assert res["status"] == kr.VALIDO and res["unmeasured"] == ["hasuji"]
    # Sem Hasuji, a nota é a base dos quatro pilares, sem a mistura de 15%.
    old = kr.decide_strike(0.9, 0.9, 0.9, 0.9, PROFILE, strike_type="MEN", hasuji_score=None)
    assert res["total_score"] == old["total_score"] == pytest.approx(0.9)


def test_hasuji_without_measure_does_not_hide_other_results():
    assert ev(hasuji_score=None, target_score=0.1)["status"] == kr.INVALIDO
    assert ev(hasuji_score=None, posture_score=0.5, fumikomi_score=0.5, target_score=0.5, zanshin_score=0.5)["status"] == kr.INVALIDO


def test_measured_hasuji_still_decides():
    res = ev(hasuji_score=0.1)
    assert res["status"] == kr.INVALIDO and "HASUJI_INCORRETO" in res["failed"]
    blended = ev(hasuji_score=0.5)["total_score"]
    assert blended == pytest.approx(0.9 * 0.85 + 0.5 * 0.15)


def test_measured_hasuji_failure_counts_when_a_required_pillar_is_missing():
    res = ev(hasuji_score=0.1, zanshin_score=None)
    assert res["status"] == kr.INVALIDO and res["failed"] == ["HASUJI_INCORRETO"]
    assert res["unmeasured"] == ["zanshin"]


def test_measured_eliminatory_failure_is_decisive_even_with_gaps():
    res = ev(posture_score=0.1, zanshin_score=None)
    assert res["status"] == kr.INVALIDO and res["failed"] == ["POSTURA_INCLINADA"]
    assert res["unmeasured"] == ["zanshin"]


def test_non_eliminatory_failure_with_gap_stays_inconclusive():
    profile = {**PROFILE, "pilares_eliminatorios": ["target_impact", "hasuji"]}
    res = kr.evaluate_measured_strike(profile, **{**GOOD, "posture_score": 0.1, "zanshin_score": None})
    assert res["status"] == kr.INCONCLUSIVO and res["failed"] == ["POSTURA_INCLINADA"]


@pytest.mark.parametrize(
    "kw,note",
    [
        ({"is_ku_totsu": True}, None),
        ({"suppressed_by": "TSUBAZERIAI"}, "Ação suprimida por Action Spotting (TSUBAZERIAI)."),
        ({"is_contact_range": False}, "Fora do Maai (Sem contato com oponente / Ku-totsu)"),
    ],
)
@pytest.mark.parametrize("gap", [False, True])
def test_decisive_post_rules_invalidate(kw, note, gap):
    res = ev(**kw, **({"hasuji_score": None} if gap else {}))
    assert res["status"] == kr.INVALIDO and res["is_valid"] is False
    if note:
        assert note in res["notes"]
    if kw.get("is_ku_totsu"):
        assert res["failed"][0] == "KU_TOTSU_VAZIO"


def test_seme_is_informative_only():
    assert ev(seme_score=None)["status"] == kr.VALIDO
    assert ev(seme_score=0.1)["seme_score"] == 0.1


def test_strike_type_normalized_and_defaults():
    res = kr.evaluate_measured_strike({}, 0.9, 0.9, 0.9, 0.9, 0.9, strike_type=None)
    assert res["strike_type"] == "MEN" and res["profile_used"] == "Custom" and res["min_total"] == 0.65
    assert res["weights_used"] == kr.DEFAULT_WEIGHTS_BY_STRIKE_TYPE["MEN"]


def test_explicit_platt_is_used():
    assert ev(platt=kr.PlattParams(a=0.0, b=0.0))["probability"] == 0.5


# --- #16: zanshin sinalizado como aproximação ----------------------------------------

def test_zanshin_reported_as_approximation_only_when_measured():
    assert ev()["approximated"] == ["zanshin"]
    assert ev(zanshin_score=None)["approximated"] == []


# --- Paridade: com tudo medido, a decisão é a do legado ---------------------------------

def test_complete_measurement_matches_legacy_decision():
    rng = random.Random(99)
    for _ in range(5000):
        vals = [rng.random() for _ in range(5)]
        ku = rng.random() < 0.1
        st = rng.choice(["MEN", "KOTE", "DO", "TSUKI"])
        new = kr.evaluate_measured_strike(PROFILE, *vals, strike_type=st, is_ku_totsu=ku)
        old = kr.decide_strike(*vals[:4], PROFILE, strike_type=st, hasuji_score=vals[4], is_ku_totsu=ku)
        assert new["is_valid"] == old["is_valid"]
        assert new["failed"] == old["failed"]
        assert new["total_score"] == old["total_score"]
        assert new["probability"] == kr.evaluate_strike(PROFILE, *vals[:4], strike_type=st, hasuji_score=vals[4], is_ku_totsu=ku)["probability"]


# --- Entradas multimodais sem notas padrão -------------------------------------------

def test_measured_inputs_keep_none():
    pin = kr.resolve_measured_inputs({}, maai_3d=None)
    assert (pin.target_score, pin.hasuji_score, pin.seme_score) == (None, None, None)
    assert pin.is_contact_range is True


def test_measured_inputs_ku_totsu_rules_unchanged():
    assert kr.resolve_measured_inputs({}, maai_3d=0.56).is_ku_totsu is True
    assert kr.resolve_measured_inputs({}, maai_3d=0.55).is_ku_totsu is False
    pin = kr.resolve_measured_inputs({"is_ku_totsu": True, "collision_score": 0.8}, maai_3d=0.1)
    assert pin.is_ku_totsu is True and pin.is_contact_range is False and pin.target_score == 0.8


# --- #17: perfis só mudam com aprovação humana ---------------------------------------

def _current():
    return kr.ProfileVersion("normal", 3, copy.deepcopy(PROFILE), "manual", "responsavel", "2026-12-01")


def test_propose_then_approve_creates_new_version_without_mutating():
    cur = _current()
    new_cfg = copy.deepcopy(PROFILE)
    new_cfg["min_total_score"] = 0.72
    prop = kr.propose(cur, new_cfg, source="otimizador", rationale="menos FP", metrics={"fp": 3})
    assert kr.diff_configs(cur.config, prop.config) == {"min_total_score": (0.70, 0.72)}
    new = kr.approve(prop, cur, approved_by="  Sensei X ", approved_at="2026-12-08")
    assert (new.version, new.approved_by, new.source, new.config["min_total_score"]) == (4, "Sensei X", "otimizador", 0.72)
    assert cur.config["min_total_score"] == 0.70
    new_cfg["min_total_score"] = 0.1
    assert new.config["min_total_score"] == 0.72


def test_nested_diff_and_identical_proposal_rejected():
    cur = _current()
    cfg = copy.deepcopy(PROFILE)
    cfg["weights"] = {"target_impact": 0.5, "fumikomi_sync": 0.25, "posture": 0.1, "zanshin": 0.15}
    assert set(kr.diff_configs(cur.config, cfg)) == {"weights.target_impact", "weights.posture"}
    with pytest.raises(kr.ProfileGovernanceError, match="idêntica"):
        kr.propose(cur, copy.deepcopy(PROFILE), "otimizador", "x")


@pytest.mark.parametrize(
    "mutate,msg",
    [
        (lambda c: c.update(min_total_score=1.2), "min_total_score"),
        (lambda c: c.update(min_total_score=True), "min_total_score"),
        (lambda c: c["weights"].pop("zanshin"), "ausentes"),
        (lambda c: c["weights"].update(zanshin=0.5), "somam"),
        (lambda c: c.update(weights_by_strike_type={"MEN": {"target_impact": 1, "fumikomi_sync": 1, "posture": 0, "zanshin": 0}}), "MEN"),
        (lambda c: c["sub_thresholds"].update(posture=-0.1), "posture"),
    ],
)
def test_invalid_proposals_rejected(mutate, msg):
    cfg = copy.deepcopy(PROFILE)
    mutate(cfg)
    with pytest.raises(kr.ProfileGovernanceError, match=msg):
        kr.propose(_current(), cfg, "otimizador", "x")


def test_approval_requires_identified_human_and_current_base():
    cur = _current()
    cfg = copy.deepcopy(PROFILE)
    cfg["min_total_score"] = 0.71
    prop = kr.propose(cur, cfg, "otimizador", "x")
    with pytest.raises(kr.ProfileGovernanceError, match="identificação"):
        kr.approve(prop, cur, approved_by="  ", approved_at="2026-12-08")
    newer = kr.ProfileVersion("normal", 4, cur.config, "manual", "a", "b")
    with pytest.raises(kr.ProfileGovernanceError, match="versão 3"):
        kr.approve(prop, newer, approved_by="a", approved_at="b")
    other = kr.ProfileVersion("rigido", 3, cur.config, "manual", "a", "b")
    with pytest.raises(kr.ProfileGovernanceError, match="rigido"):
        kr.approve(prop, other, approved_by="a", approved_at="b")


def test_real_legacy_profiles_pass_validation(real_profiles):
    for cfg in real_profiles.values():
        kr.validate_profile(cfg)


# --- #13: Ku-totsu 0,55 mantido, configurável por perfil e monitorado --------------------

def test_ku_totsu_threshold_default_and_profile():
    assert kr.ku_totsu_threshold() == 0.55 == kr.ku_totsu_threshold({})
    assert kr.ku_totsu_threshold({"ku_totsu_maai_3d": 0.52}) == 0.52


def test_measured_inputs_use_profile_threshold_and_record_evidence():
    default = kr.resolve_measured_inputs({}, maai_3d=0.53)
    assert default.is_ku_totsu is False and default.maai_3d == 0.53 and default.ku_totsu_threshold == 0.55
    recal = kr.resolve_measured_inputs({}, maai_3d=0.53, profile={"ku_totsu_maai_3d": 0.52})
    assert recal.is_ku_totsu is True and recal.ku_totsu_threshold == 0.52


def test_ku_totsu_threshold_changes_only_via_governance():
    cur = _current()
    cfg = copy.deepcopy(PROFILE)
    cfg["ku_totsu_maai_3d"] = 0.52
    new = kr.approve(kr.propose(cur, cfg, "monitoramento", "muitos casos limítrofes"), cur, "Sensei", "2026-12-09")
    assert kr.ku_totsu_threshold(new.config) == 0.52
    cfg["ku_totsu_maai_3d"] = 1.5
    with pytest.raises(kr.ProfileGovernanceError, match="ku_totsu_maai_3d"):
        kr.propose(cur, cfg, "monitoramento", "x")


def test_summarize_ku_totsu():
    empty = kr.summarize_ku_totsu([None, None])
    assert empty == {"threshold": 0.55, "margin": 0.05, "n": 0, "unmeasured": 2}
    res = kr.summarize_ku_totsu(iter([0.2, 0.52, 0.56, 0.9, None]))
    assert (res["n"], res["unmeasured"], res["above"], res["near_threshold"]) == (4, 1, 2, 2)
    assert res["share_above"] == 0.5 and res["median"] == pytest.approx(0.54)
    assert (res["min"], res["max"]) == (0.2, 0.9)
