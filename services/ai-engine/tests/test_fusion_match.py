"""Análise fundida de uma luta gravada por várias câmeras (F08-05a, #219; decisões F1 a F7).

As câmeras são lutas sintéticas iguais (os mesmos golpes), com ruído, fps e deslocamentos diferentes. O intervalo de
666 ms e os casos de borda usam análises falsas, só com os golpes detectados e trilhas vazias.
"""

from __future__ import annotations

import json
import math
from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")

import senpai_kendo_rules as kr
import senpai_schemas as schemas
from conftest import LEGACY_ROOT
from match_scene import LEGACY_FPS, MODEL, H, Scene, Strike, W, build

from senpai_ai_engine.fusion import match as fm
from senpai_ai_engine.fusion.measured import COOLDOWN_MS
from senpai_ai_engine.legacy_adapter import frame_to_legacy
from senpai_ai_engine.pipeline import TrackedVideo, analyze_tracks
from senpai_ai_engine.strikes.measured import AKA, SHIRO
from senpai_ai_engine.tracking import CombatantTracker

PROFILES_FILE = LEGACY_ROOT / "config" / "calibration_profiles.json"


@pytest.fixture(scope="module")
def profiles():
    with PROFILES_FILE.open(encoding="utf-8") as fh:
        config = json.load(fh)
    return {key: kr.ProfileVersion(key, 1, config[key], "legado v0.4.2.0", "teste", "2026-12-09") for key in config}


@pytest.fixture(scope="module")
def profile(profiles):
    return profiles["normal"]


def track(scene):
    tracker = CombatantTracker()
    aka, shiro = [], []
    for pf, img in zip(scene.frames, scene.images):
        cands = frame_to_legacy(pf)
        tf = tracker.track([c.landmarks for c in cands], frame=img, synthesized=[c.synthesized for c in cands])
        aka.append(tf.aka)
        shiro.append(tf.shiro)
    return TrackedVideo("cena", W, H, MODEL, tuple(range(scene.n)), tuple(f.timestamp_ms for f in scene.frames),
                        tuple(aka), tuple(shiro))


STRIKES = [Strike(0, 90, "MEN"), Strike(1, 160, "KOTE"), Strike(0, 230, "DO")]


def camera(seed: int, profile, delay: int = 0, fps: float = LEGACY_FPS, swap: bool = False):
    """A mesma luta, com ruído próprio; ``delay`` quadros a mais antes do início (a câmera ligou antes).

    Com outro fps, os quadros da cena são convertidos para os mesmos instantes.
    """
    k = fps / LEGACY_FPS
    at = lambda frame: round(frame * k) + delay
    scene = build(Scene(at(300), fps, [(at(10), at(40))],
                        [Strike(s.fighter, at(s.impact), s.target) for s in STRIKES], seed=seed))
    tracked = track(scene)
    if swap:
        tracked = TrackedVideo(tracked.source_id, tracked.width, tracked.height, tracked.model,
                               tracked.frame_indices, tracked.timestamps_ms, tracked.shiro, tracked.aka)
    return analyze_tracks(tracked, fps, profile), -delay * 1000.0 / fps


def source(i: int, analysis, offset: float = 0.0, swapped: bool = False):
    return fm.FusionSource(f"video-{i}", str(i), analysis, offset, f"analise-{i}", "cd" * 32, swapped)


def test_mesma_luta_em_tres_cameras_sem_golpe_duplicado(profile):
    sources = []
    for i in range(3):
        analysis, offset = camera(i + 1, profile)
        sources.append(source(i + 1, analysis, offset))
    per_camera = [len(s.analysis.strikes) + len(s.analysis.undetermined) for s in sources]
    assert all(n >= 1 for n in per_camera)

    fused = fm.fuse_match(sources, profile)
    # Cada golpe da cena vira um golpe fundido só; os outros candidatos foram absorvidos por ele.
    assert len(fused.strikes) == len(STRIKES)
    assert sum(1 + len(s.absorbed) for s in fused.strikes) == sum(per_camera)
    for item, esperado in zip(fused.strikes, STRIKES):
        assert item.result.attacker_id == (AKA if esperado.fighter == 0 else SHIRO)
        assert item.result.num_cameras == 3
        assert item.result.required_quorum == 2
        assert abs(item.result.impact_ms - esperado.impact * 1000.0 / LEGACY_FPS) < 4 * 1000.0 / LEGACY_FPS
        assert {c.camera_id for c in item.absorbed} <= {"video-1", "video-2", "video-3"}

    doc = fm.fused_match_document(fused, ["sem_imagem"])
    schemas.validate(doc, schemas.FUSED_MATCH_ANALYSIS_V1)
    json.dumps(doc, allow_nan=False)
    assert doc["fusion"] == {"profile_name": "normal", "window_ms": pytest.approx(333.0),
                             "cooldown_ms": pytest.approx(666.0), "velocity_threshold": 0.025}
    assert [c["camera_id"] for c in doc["cameras"]] == ["video-1", "video-2", "video-3"]
    assert doc["cameras"][0]["analysis_id"] == "analise-1"
    assert sum(doc["counts"].values()) == len(doc["strikes"]) == len(STRIKES)
    assert doc["profile"] == {"key": "normal", "version": 1, "approved_at": "2026-12-09"}
    assert "teste" not in json.dumps(doc)  # quem aprovou o perfil não vai para o resultado
    assert "is_ippon" not in json.dumps(doc) and "probability" not in json.dumps(doc)


def test_deslocamento_e_fps_diferentes_alinham_as_cameras(profile):
    a, offset_a = camera(1, profile)
    b, offset_b = camera(2, profile, delay=40)
    c, offset_c = camera(3, profile, fps=25.0)
    assert offset_b < 0
    fused = fm.fuse_match([source(1, a, offset_a), source(2, b, offset_b), source(3, c, offset_c)], profile)
    # Cada golpe da cena aparece uma vez só, com as três câmeras; uma detecção espúria de uma câmera pode sobrar.
    for esperado in STRIKES:
        assert len(perto(fused, esperado)) == 1
        item = perto(fused, esperado)[0]
        assert {item.trigger.camera_id, *(c.camera_id for c in item.absorbed)} == {"video-1", "video-2", "video-3"}
    for item in fused.strikes:
        tempos = [item.trigger.time_ms] + [c.time_ms for c in item.absorbed]
        assert max(tempos) - min(tempos) < COOLDOWN_MS

    # Sem o deslocamento, a câmera que ligou antes fica fora de sincronia e repete golpes.
    com_ajuste = fm.fuse_match([source(1, a), source(2, b, offset_b)], profile)
    sem_ajuste = fm.fuse_match([source(1, a), source(2, b)], profile)
    assert len(sem_ajuste.strikes) > len(com_ajuste.strikes)


def perto(fused, esperado):
    """Golpes fundidos do mesmo lado a menos de meio intervalo do golpe da cena."""
    lado = AKA if esperado.fighter == 0 else SHIRO
    instante = esperado.impact * 1000.0 / LEGACY_FPS
    return [s for s in fused.strikes if s.result.attacker_id == lado and abs(s.result.impact_ms - instante) < 333]


def test_lados_trocados_pela_correcao_voltam_ao_mesmo_atacante(profile):
    a, _ = camera(1, profile)
    b, _ = camera(2, profile, swap=True)
    errado = fm.fuse_match([source(1, a), source(2, b)], profile)
    b_corrigida, _ = camera(2, profile)
    certo = fm.fuse_match([source(1, a), source(2, b_corrigida, swapped=True)], profile)
    assert len(certo.strikes) == len(STRIKES)
    lados = {c.attacker_id for s in errado.strikes for c in (s.trigger, *s.absorbed)}
    assert lados == {AKA, SHIRO}
    doc = fm.fused_match_document(certo)
    assert [c["sides_swapped"] for c in doc["cameras"]] == [False, True]
    assert doc["flags"] == []


@pytest.mark.parametrize(("name", "quorum"), [("permissivo", 2), ("normal", 2), ("rigido", 3)])
def test_perfil_escolhe_o_quorum_e_o_limiar(profiles, name, quorum):
    sources = []
    for i in range(3):
        analysis, offset = camera(i + 1, profiles[name])
        sources.append(source(i + 1, analysis, offset))
    fused = fm.fuse_match(sources, profiles[name])
    assert fused.profile_name == name
    assert {s.result.required_quorum for s in fused.strikes} == {quorum}
    doc = fm.fused_match_document(fused)
    schemas.validate(doc)
    assert doc["fusion"]["velocity_threshold"] == {"permissivo": 0.018, "normal": 0.025, "rigido": 0.032}[name]


# --- Intervalo e bordas, com análises falsas -------------------------------------------------------------------

def strike(frame: int, attacker: str = AKA, kind: str | None = "MEN", within: bool = True):
    return SimpleNamespace(impact_frame=frame, attacker_id=attacker, strike_type=kind, within_bounds=within)


class Sized(SimpleNamespace):
    def __len__(self) -> int:
        return len(self.aka)


def fake_sized(strikes=(), undetermined=(), n: int = 2000, fps: float = 1000.0):
    """Análise falsa a 1000 fps (quadro = ms), sem poses observadas."""
    return SimpleNamespace(
        tracked=Sized(aka=(None,) * n, shiro=(None,) * n),
        fps=fps,
        strikes=[SimpleNamespace(strike=s) for s in strikes],
        undetermined=list(undetermined),
    )


@pytest.mark.parametrize(("second", "fused_count"), [(665, 1), (666, 2)])
def test_intervalo_de_666_ms_nos_limites(profile, second, fused_count):
    sources = [source(1, fake_sized([strike(100)])), source(2, fake_sized([strike(100 + second)]))]
    fused = fm.fuse_match(sources, profile)
    assert len(fused.strikes) == fused_count
    if fused_count == 1:
        assert [c.time_ms for c in fused.strikes[0].absorbed] == [100.0 + second]


def test_aiuchi_de_lados_diferentes_vira_um_golpe_so(profile):
    sources = [source(1, fake_sized([strike(500, AKA)])), source(2, fake_sized([strike(600, SHIRO, "KOTE")]))]
    fused = fm.fuse_match(sources, profile)
    assert len(fused.strikes) == 1
    item = fused.strikes[0]
    assert item.trigger.attacker_id == AKA and item.absorbed[0].attacker_id == SHIRO
    doc = fm.fused_match_document(fused)
    schemas.validate(doc)
    assert doc["strikes"][0]["absorbed"] == [{"camera_id": "video-2", "attacker_id": "SHIRO", "strike_type": "KOTE",
                                              "frame": 600, "time_ms": 600.0, "within_bounds": True}]


def test_indeterminado_dispara_sem_tecnica_de_referencia_e_deslocamento_conta(profile):
    sources = [
        source(1, fake_sized(undetermined=[strike(300, SHIRO, None, within=False)])),
        source(2, fake_sized([strike(100)]), offset=1000.0),
    ]
    found = fm.candidates(sources)
    assert [(c.camera_id, c.time_ms) for c in found] == [("video-1", 300.0), ("video-2", 1100.0)]
    fused = fm.fuse_match(sources, profile)
    first = fused.strikes[0]
    assert first.result.reference_technique is None and first.trigger.within_bounds is False
    # Sem poses observadas, cada câmera é inconclusiva (oclusão) e o conjunto também.
    assert first.result.status == kr.INCONCLUSIVO
    doc = fm.fused_match_document(fused)
    schemas.validate(doc)
    assert doc["strikes"][0]["cameras"][0]["reason"] == "oclusao"
    assert doc["counts"] == {"VALIDO": 0, "INVALIDO": 0, "INCONCLUSIVO": 2}


def test_empate_de_tempo_segue_a_ordem_das_cameras(profile):
    sources = [source(1, fake_sized([strike(200, SHIRO)])), source(2, fake_sized([strike(200, AKA)]))]
    assert [c.camera_id for c in fm.candidates(sources)] == ["video-1", "video-2"]


def test_luta_sem_golpes(profile):
    fused = fm.fuse_match([source(1, fake_sized()), source(2, fake_sized())], profile)
    assert fused.strikes == ()
    doc = fm.fused_match_document(fused, ["sem_imagem"])
    schemas.validate(doc)
    assert doc["counts"] == {"VALIDO": 0, "INVALIDO": 0, "INCONCLUSIVO": 0}


def test_entradas_recusadas(profile, profiles):
    um = [source(1, fake_sized())]
    with pytest.raises(ValueError, match="de 2 a 4"):
        fm.fuse_match(um, profile)
    with pytest.raises(ValueError, match="de 2 a 4"):
        fm.fuse_match([source(i, fake_sized()) for i in range(5)], profile)
    with pytest.raises(ValueError, match="repetida"):
        fm.fuse_match([source(1, fake_sized()), source(1, fake_sized())], profile)
    with pytest.raises(TypeError):
        fm.fuse_match([source(1, fake_sized()), source(2, fake_sized())], profile.config)  # type: ignore[arg-type]
    outro = kr.ProfileVersion("custom", 1, profile.config, "teste", "teste", "2026-12-09")
    with pytest.raises(ValueError, match="perfil de fusão desconhecido"):
        fm.fuse_match([source(1, fake_sized()), source(2, fake_sized())], outro)


def test_valor_nao_finito_nao_entra_no_documento():
    assert fm._number(None) is None
    with pytest.raises(ValueError):
        fm._number(math.nan)
    assert fm._measurement(None) is None
