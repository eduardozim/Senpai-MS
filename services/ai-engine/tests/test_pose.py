"""Inferência YOLO26: carregamento estrito, contrato pose.v1 e equivalência do adaptador em saídas reais."""

from __future__ import annotations

import json
import shutil

import numpy as np
import pytest
import senpai_schemas as s
from conftest import LEGACY_ROOT, MANIFEST, fake_result

from senpai_ai_engine.legacy_adapter import frame_to_legacy
from senpai_ai_engine.pose import (
    LEGACY_INFERENCE_PARAMS,
    ModelLoadError,
    ModelManifest,
    Yolo26PoseEstimator,
    result_to_pose_frame,
    sha256_of,
    verify_architecture,
    verify_weights,
)

INFO = s.ModelInfo("yolo26n-pose", "0" * 64, "cuda", "fp16", {})


def _manifest_copy(tmp_path, weights_src, **overrides):
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    data.update(overrides)
    shutil.copy(weights_src, tmp_path / data["file"])
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


# --- Sem GPU -----------------------------------------------------------------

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


# --- GPU (YOLO26 real) ------------------------------------------------------------

@pytest.mark.gpu
def test_cuda_unavailable_raises_instead_of_cpu_fallback(monkeypatch):
    torch = pytest.importorskip("torch")
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    with pytest.raises(ModelLoadError, match="Não há fallback"):
        Yolo26PoseEstimator(MANIFEST)


@pytest.mark.gpu
def test_unloadable_weights_raise(tmp_path):
    (tmp_path / "w.pt").write_bytes(b"nao e um modelo")
    path = tmp_path / "manifest.json"
    sha = sha256_of(tmp_path / "w.pt")
    path.write_text(json.dumps({"name": "x", "file": "w.pt", "sha256": sha, "arch_yaml": "a", "head": "h"}))
    with pytest.raises(ModelLoadError, match="Falha ao carregar"):
        Yolo26PoseEstimator(path)


@pytest.mark.gpu
def test_fake_yolo26_from_legacy_is_rejected(tmp_path):
    """Achado A1: o 'yolov26n-pose.pt' do legado é YOLOv8n. Com o hash correto dele, a arquitetura denuncia."""
    fake = LEGACY_ROOT / "models" / "yolov26n-pose.pt"
    if not fake.is_file():  # pragma: no cover
        pytest.skip("arquivo do legado ausente")
    path = _manifest_copy(tmp_path, fake, file="yolov26n-pose.pt", sha256=sha256_of(fake))
    with pytest.raises(ModelLoadError, match="Arquitetura divergente"):
        Yolo26PoseEstimator(path)


@pytest.mark.gpu
def test_estimator_metadata(estimator):
    info = estimator.model_info
    assert info.runtime == "cuda" and info.precision == "fp16"
    assert info.params == LEGACY_INFERENCE_PARAMS
    assert info.weights_sha256 == ModelManifest.load(MANIFEST).sha256


@pytest.mark.gpu
def test_fp32_mode_is_reported(estimator):
    fp32 = Yolo26PoseEstimator(MANIFEST, half=False)
    assert fp32.model_info.precision == "fp32"
    (frame,) = fp32.predict([np.zeros((480, 640, 3), np.uint8)], "vazio", [0], [0.0])
    assert frame.model.precision == "fp32"


@pytest.mark.gpu
def test_predict_validates_inputs(estimator):
    assert estimator.predict([], "s", [], []) == []
    with pytest.raises(ValueError):
        estimator.predict([np.zeros((10, 10, 3), np.uint8)], "s", [0, 1], [0.0])


@pytest.mark.gpu
def test_predict_real_images_produces_valid_pose_v1(estimator, sample_images):
    names = list(sample_images)
    frames = estimator.predict([sample_images[n] for n in names], "amostras", list(range(len(names))), [i * 33.3 for i in range(len(names))])
    total = 0
    for frame, name in zip(frames, names):
        s.validate(frame.to_dict())
        h, w = sample_images[name].shape[:2]
        assert (frame.width, frame.height) == (w, h)
        total += len(frame.persons)
    assert total >= 4  # bus.jpg e zidane.jpg têm pessoas visíveis


@pytest.mark.gpu
def test_blank_frame_has_no_persons(estimator):
    (frame,) = estimator.predict([np.zeros((480, 640, 3), np.uint8)], "vazio", [0], [0.0])
    assert frame.persons == ()


@pytest.mark.gpu
@pytest.mark.legacy
def test_adapter_matches_legacy_on_real_yolo26_outputs(estimator, sample_images, legacy):
    from test_legacy_adapter import _assert_same

    for img in sample_images.values():
        (res,) = estimator.predict_raw([img])
        h, w = img.shape[:2]
        old = legacy.detector._single_yolo_result_to_landmarks(res, w, h)
        new = frame_to_legacy(estimator.result_to_frame(res, "s", 0, 0.0))
        assert len(new) > 0
        _assert_same(old, new)
