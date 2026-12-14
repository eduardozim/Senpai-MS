"""Referência PyTorch (torch_pose.py): carregamento estrito, contrato pose.v1 e caminho real em CPU.

Vieram de services/ai-engine/tests (test_pose.py e os testes `gpu` de test_pipeline.py e
test_training.py), #83. Os que precisam do modelo, do PyTorch, do legado ou do ai-engine se pulam
sozinhos sem eles (no CI, por exemplo).
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import senpai_schemas as s

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from torch_pose import (
    LEGACY_INFERENCE_PARAMS,
    ModelLoadError,
    ModelManifest,
    Yolo26PoseEstimator,
    result_to_pose_frame,
    sha256_of,
    verify_architecture,
    verify_weights,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
LEGACY_ROOT = REPO_ROOT / "legacy" / "streamlit"
MANIFEST = REPO_ROOT / "models" / "pose" / "yolo26" / "manifest.json"
PROFILES_FILE = LEGACY_ROOT / "config" / "calibration_profiles.json"
INFO = s.ModelInfo("yolo26n-pose", "0" * 64, "cpu", "fp32", {})


class _Arr:
    """Imita um tensor do Ultralytics (``.cpu().numpy()``)."""

    def __init__(self, values):
        self._a = np.asarray(values, dtype=np.float32)

    def cpu(self):
        return self

    def numpy(self):
        return self._a


def fake_result(kpts, width, height, boxes=True, keypoints=True):
    """Resultado mínimo compatível com ultralytics.engine.results.Results."""
    kpts = np.asarray(kpts, dtype=np.float32).reshape(-1, 17, 3)
    n = len(kpts)
    return SimpleNamespace(
        orig_shape=(height, width),
        keypoints=SimpleNamespace(data=_Arr(kpts)) if keypoints else None,
        boxes=SimpleNamespace(conf=_Arr([0.9] * n), xyxyn=_Arr([[0.1, 0.2, 0.3, 0.4]] * n)) if boxes else None,
    )


def _manifest_copy(tmp_path, weights_src, **overrides):
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    data.update(overrides)
    shutil.copy(weights_src, tmp_path / data["file"])
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def estimator():
    pytest.importorskip("torch")
    pytest.importorskip("ultralytics")
    if not ModelManifest.load(MANIFEST).weights_path.is_file():
        pytest.skip("pesos do YOLO26 ausentes (fora do Git)")
    return Yolo26PoseEstimator(MANIFEST)


@pytest.fixture(scope="module")
def sample_images():
    cv2 = pytest.importorskip("cv2")
    ultralytics_utils = pytest.importorskip("ultralytics.utils")
    images = {p.name: cv2.imread(str(p)) for p in sorted(Path(ultralytics_utils.ASSETS).glob("*.jpg"))}
    if not images:  # pragma: no cover
        pytest.skip("imagens de exemplo do Ultralytics ausentes")
    return images


@pytest.fixture(scope="module")
def legacy():
    """Detector do legado usado como oráculo (somente leitura)."""
    if str(LEGACY_ROOT) not in sys.path:
        sys.path.insert(0, str(LEGACY_ROOT))
    try:
        from src.vision.pose_detector import PoseDetector  # type: ignore[import-not-found]
    except ImportError as exc:  # pragma: no cover - depende do ambiente
        pytest.skip(f"dependências do legado ausentes: {exc}")
    return PoseDetector.__new__(PoseDetector)


def _bus_video(tmp_path, img):
    import cv2

    h, w = img.shape[:2]
    path = tmp_path / "bus.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 30.0, (w, h))
    for _ in range(12):
        writer.write(img)
    writer.release()
    return path


# --- Sem modelo ---------------------------------------------------------------------------------

def test_manifest_points_to_real_yolo26():
    man = ModelManifest.load(MANIFEST)
    assert (man.head, man.arch_yaml) == ("Pose26", "yolo26n-pose.yaml")
    assert man.weights_path.name == "yolo26n-pose.pt"


def test_missing_weights_raise(tmp_path):
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps({"name": "x", "file": "nao.pt", "sha256": "0" * 64, "arch_yaml": "a", "head": "h"}))
    with pytest.raises(ModelLoadError, match="não encontrados"):
        verify_weights(ModelManifest.load(path))


def test_sha_mismatch_raises(tmp_path):
    (tmp_path / "w.pt").write_bytes(b"conteudo qualquer")
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps({"name": "x", "file": "w.pt", "sha256": "0" * 64, "arch_yaml": "a", "head": "h"}))
    with pytest.raises(ModelLoadError, match="SHA-256"):
        verify_weights(ModelManifest.load(path))
    assert sha256_of(tmp_path / "w.pt") != "0" * 64


def test_architecture_check_without_yaml(tmp_path):
    class Head: ...
    fake = type("M", (), {})()
    fake.model = type("Inner", (), {"model": [Head()], "yaml": None})()
    man = ModelManifest("x", tmp_path / "w.pt", "0" * 64, "yolo26n-pose.yaml", "Pose26")
    with pytest.raises(ModelLoadError, match="Head/None"):
        verify_architecture(fake, man)


def test_result_conversion_without_boxes_or_keypoints():
    kp = np.tile([[640.0, 360.0, 0.9]], (17, 1))
    frame = result_to_pose_frame(fake_result([kp], 1280, 720, boxes=False), INFO, "src", 5, 166.6)
    assert frame.persons[0].score == 0.0 and frame.persons[0].bbox == (0.0, 0.0, 0.0, 0.0)
    assert frame.persons[0].keypoint("NOSE").x == 0.5
    s.validate(frame.to_dict())
    empty = result_to_pose_frame(fake_result([], 1280, 720, keypoints=False), INFO, "src", 0, 0)
    assert empty.persons == ()


# --- PyTorch em CPU (YOLO26 real) ---------------------------------------------------------------

def test_unloadable_weights_raise(tmp_path):
    pytest.importorskip("ultralytics")
    (tmp_path / "w.pt").write_bytes(b"nao e um modelo")
    path = tmp_path / "manifest.json"
    sha = sha256_of(tmp_path / "w.pt")
    path.write_text(json.dumps({"name": "x", "file": "w.pt", "sha256": sha, "arch_yaml": "a", "head": "h"}))
    with pytest.raises(ModelLoadError, match="Falha ao carregar"):
        Yolo26PoseEstimator(path)


def test_fake_yolo26_from_legacy_is_rejected(tmp_path):
    """Achado A1: o 'yolov26n-pose.pt' do legado é YOLOv8n. Com o hash correto dele, a arquitetura denuncia."""
    pytest.importorskip("ultralytics")
    fake = LEGACY_ROOT / "models" / "yolov26n-pose.pt"
    if not fake.is_file():  # pragma: no cover
        pytest.skip("arquivo do legado ausente")
    path = _manifest_copy(tmp_path, fake, file="yolov26n-pose.pt", sha256=sha256_of(fake))
    with pytest.raises(ModelLoadError, match="Arquitetura divergente"):
        Yolo26PoseEstimator(path)


def test_estimator_metadata(estimator):
    info = estimator.model_info
    assert info.runtime == "cpu" and info.precision == "fp32"
    assert info.params == LEGACY_INFERENCE_PARAMS
    assert info.weights_sha256 == ModelManifest.load(MANIFEST).sha256


def test_predict_validates_inputs(estimator):
    assert estimator.predict([], "s", [], []) == []
    with pytest.raises(ValueError):
        estimator.predict([np.zeros((10, 10, 3), np.uint8)], "s", [0, 1], [0.0])


def test_predict_real_images_produces_valid_pose_v1(estimator, sample_images):
    names = list(sample_images)
    frames = estimator.predict(
        [sample_images[n] for n in names], "amostras", list(range(len(names))), [i * 33.3 for i in range(len(names))]
    )
    total = 0
    for frame, name in zip(frames, names):
        s.validate(frame.to_dict())
        h, w = sample_images[name].shape[:2]
        assert (frame.width, frame.height) == (w, h)
        assert frame.model.runtime == "cpu" and frame.model.precision == "fp32"
        total += len(frame.persons)
    assert total >= 4  # bus.jpg e zidane.jpg têm pessoas visíveis


def test_blank_frame_has_no_persons(estimator):
    (frame,) = estimator.predict([np.zeros((480, 640, 3), np.uint8)], "vazio", [0], [0.0])
    assert frame.persons == ()


def test_adapter_matches_legacy_on_real_yolo26_outputs(estimator, sample_images, legacy):
    """O adaptador do ai-engine reproduz o legado em saídas reais do YOLO26 (somente leitura do legado)."""
    adapter = pytest.importorskip("senpai_ai_engine.legacy_adapter")
    for img in sample_images.values():
        (res,) = estimator.predict_raw([img])
        h, w = img.shape[:2]
        old = legacy._single_yolo_result_to_landmarks(res, w, h)
        new = adapter.frame_to_legacy(estimator.result_to_frame(res, "s", 0, 0.0))
        assert len(new) > 0
        assert len(old) == len(new)
        for old_person, cand in zip(old, new):
            assert set(old_person) == set(cand.landmarks)
            for name, o in old_person.items():
                n = cand.landmarks[name]
                assert (o["px"], o["py"], o["z"]) == (n["px"], n["py"], n["z"]), name
                assert o["visibility"] == pytest.approx(n["visibility"], abs=1e-12)
                # o legado divide em float32; aqui em float64
                assert o["x"] == pytest.approx(n["x"], abs=1e-6), name
                assert o["y"] == pytest.approx(n["y"], abs=1e-6), name


def test_real_estimator_runs_the_whole_pipeline(tmp_path, estimator, sample_images):
    """Smoke test: YOLO26 real num vídeo montado com bus.jpg. Verifica o caminho, não avalia golpes."""
    pytest.importorskip("senpai_video_engine")
    kr = pytest.importorskip("senpai_kendo_rules")
    pipeline = pytest.importorskip("senpai_ai_engine.pipeline")
    profiles = json.loads(PROFILES_FILE.read_text(encoding="utf-8"))
    profile = kr.ProfileVersion("normal", 1, profiles["normal"], "legado v0.4.2.0", "teste", "2026-12-09")
    img = sample_images["bus.jpg"]
    h, w = img.shape[:2]
    doc = pipeline.analyze_video(_bus_video(tmp_path, img), estimator, profile, batch_size=4)
    s.validate(doc)
    assert doc["tracking"]["frames"] == 12 and doc["read"]["status"] == "COMPLETO"
    assert doc["pose_model"]["weights_sha256"] == estimator.model_info.weights_sha256
    assert (doc["video"]["width"], doc["video"]["height"]) == (w, h)


def test_real_estimator_runs_the_training_pipeline(tmp_path, estimator, sample_images):
    """Smoke test: YOLO26 real num vídeo montado com bus.jpg. Verifica o caminho, não a análise."""
    pytest.importorskip("senpai_video_engine")
    training = pytest.importorskip("senpai_ai_engine.training.video")
    doc = training.analyze_training_video(
        _bus_video(tmp_path, sample_images["bus.jpg"]), estimator, batch_size=4, modality_key="suburi"
    )
    s.validate(doc)
    assert doc["tracking"]["frames"] == 12 and doc["tracking"]["kenshis"]
    assert doc["pose_model"]["weights_sha256"] == estimator.model_info.weights_sha256
