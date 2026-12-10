"""Leitura de vídeo: diferencial contra o legado (frames idênticos) e regras aprovadas em 2026-12-09.

Os vídeos de teste são gerados com o OpenCV na pasta temporária do pytest (fora do repositório).
Casos que um arquivo real não produz com facilidade (fps ausente, fps variável, erro no meio da
leitura) usam um leitor simulado no lugar do ``cv2.VideoCapture``.
"""

from __future__ import annotations

import gzip
import hashlib
import pickle
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

import senpai_video_engine as ve
from senpai_video_engine import features as vf
from senpai_video_engine import reader as vr
from senpai_video_engine import source as vs

REPO_ROOT = Path(__file__).resolve().parents[3]
LEGACY_ROOT = REPO_ROOT / "legacy" / "streamlit"


def make_video(path: Path, n: int = 40, fps: float = 25.0, size=(64, 48), seed: int = 0) -> Path:
    rng = np.random.default_rng(seed)
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, size)
    for i in range(n):
        img = rng.integers(0, 255, (size[1], size[0], 3), dtype=np.uint8)
        w.write(img)
    w.release()
    return path


@pytest.fixture
def video(tmp_path):
    return make_video(tmp_path / "v.avi")


def truncate(src: Path, dst: Path, fraction=0.6) -> Path:
    data = src.read_bytes()
    dst.write_bytes(data[: int(len(data) * fraction)])
    return dst


# --- Leitor simulado --------------------------------------------------------------------------

class FakeCapture:
    def __init__(self, n=5, stamps=None, fps=30.0, count=None, size=(4, 3), opened=True,
                 raise_at=None, grab_fail_at=None, on_read=None, backend="FAKE"):
        self.n = n
        self.stamps = stamps if stamps is not None else [i * 1000.0 / 30 for i in range(n)]
        self.props = {cv2.CAP_PROP_FPS: fps, cv2.CAP_PROP_FRAME_COUNT: n if count is None else count,
                      cv2.CAP_PROP_FRAME_WIDTH: size[0], cv2.CAP_PROP_FRAME_HEIGHT: size[1]}
        self.opened = opened
        self.raise_at = raise_at
        self.grab_fail_at = grab_fail_at
        self.on_read = on_read
        self.backend = backend
        self.pos = 0
        self.released = False

    def isOpened(self):
        return self.opened

    def release(self):
        self.released = True

    def getBackendName(self):
        return self.backend

    def get(self, prop):
        if prop == cv2.CAP_PROP_POS_MSEC:
            return self.stamps[self.pos - 1]
        return self.props[prop]

    def read(self):
        if self.raise_at is not None and self.pos == self.raise_at:
            raise RuntimeError("falha do decodificador")
        if self.pos >= self.n:
            return False, None
        if self.on_read:
            self.on_read(self.pos)
        self.pos += 1
        return True, np.full((3, 4, 3), self.pos, np.uint8)

    def grab(self):
        if self.pos >= self.n or self.pos == self.grab_fail_at:
            return False
        self.pos += 1
        return True


def factory(**kw):
    made = []

    def make(_path):
        cap = FakeCapture(**kw)
        made.append(cap)
        return cap
    make.made = made
    return make


@pytest.fixture
def anyfile(tmp_path):
    p = tmp_path / "x.bin"
    p.write_bytes(b"conteudo")
    return p


# --- Origem e sondagem (V1, V6, V9) -----------------------------------------------------------

@pytest.mark.parametrize("url", ["http://exemplo/v.mp4", "https://x/y", "rtsp://cam/1", "rtmp://a/b", "s3://bucket/k"])
def test_urls_are_refused(url):
    with pytest.raises(ve.VideoError) as exc:
        vs.local_path(url)
    assert exc.value.code == "origem_nao_local"


def test_local_path_errors_do_not_reveal_the_file(tmp_path):
    secret = tmp_path / "joao_da_silva_menor.mp4"
    cases = {secret: "arquivo_inexistente", tmp_path: "nao_e_arquivo"}
    empty = tmp_path / "vazio_maria.mp4"
    empty.write_bytes(b"")
    cases[empty] = "arquivo_vazio"
    for path, code in cases.items():
        with pytest.raises(ve.VideoError) as exc:
            vs.local_path(path)
        assert exc.value.code == code
        assert "joao" not in str(exc.value) and "maria" not in str(exc.value)
    with pytest.raises(ve.VideoError) as exc:
        vs.local_path(b"bytes")
    assert exc.value.code == "origem_invalida"


def test_probe_real_video(video):
    meta = ve.probe(video)
    assert (meta.width, meta.height, meta.container_fps, meta.container_frame_count) == (64, 48, 25.0, 40)
    assert meta.timestamp_source == vs.TIMESTAMPS_FROM_DECODER and meta.backend


def test_probe_refuses_non_video(anyfile):
    with pytest.raises(ve.VideoError) as exc:
        ve.probe(anyfile)
    assert exc.value.code == "formato_nao_suportado"


def test_probe_open_failures_release(anyfile):
    f = factory(opened=False)
    with pytest.raises(ve.VideoError):
        ve.probe(anyfile, f)
    assert f.made[0].released
    with pytest.raises(ve.VideoError) as exc:
        ve.probe(anyfile, lambda _p: None)
    assert exc.value.code == "formato_nao_suportado"


def test_probe_without_frames(anyfile):
    with pytest.raises(ve.VideoError) as exc:
        ve.probe(anyfile, factory(n=0, stamps=[]))
    assert exc.value.code == "sem_frames"


def test_probe_size_from_first_frame_and_unknown_count(anyfile):
    meta = ve.probe(anyfile, factory(size=(0, 0), count=0))
    assert (meta.width, meta.height) == (4, 3) and meta.container_frame_count is None


def test_v1_no_invented_fps(anyfile):
    # Instantes que não crescem, mas com fps no arquivo: instantes pelo fps do arquivo.
    meta = ve.probe(anyfile, factory(stamps=[0.0] * 5))
    assert meta.timestamp_source == vs.TIMESTAMPS_FROM_CONTAINER_FPS
    # Instante inicial negativo também não serve.
    assert ve.probe(anyfile, factory(stamps=[-5.0, 1, 2, 3, 4])).timestamp_source == vs.TIMESTAMPS_FROM_CONTAINER_FPS
    # Sem fps e sem instantes crescentes: recusado (o legado usaria 30 fps).
    with pytest.raises(ve.VideoError) as exc:
        ve.probe(anyfile, factory(stamps=[0.0] * 5, fps=0.0))
    assert exc.value.code == "fps_indisponivel"
    # Sem fps no arquivo, instantes crescentes bastam.
    meta = ve.probe(anyfile, factory(fps=0.0))
    assert meta.container_fps is None and meta.timestamp_source == vs.TIMESTAMPS_FROM_DECODER
    # Um frame só, sem fps: o instante existe, o fps não.
    assert ve.probe(anyfile, factory(n=1, stamps=[0.0], fps=0.0)).timestamp_source == vs.TIMESTAMPS_FROM_DECODER
    with pytest.raises(ve.VideoError):
        ve.probe(anyfile, factory(n=1, stamps=[-1.0], fps=0.0))


# --- Leitura (V2–V4) --------------------------------------------------------------------------

def test_read_real_video(video):
    frames, rep = ve.read_all(video, batch_size=7)
    assert [f.index for f in frames] == list(range(40))
    assert [f.timestamp_ms for f in frames] == pytest.approx([i * 40.0 for i in range(40)])
    assert all(f.image.shape == (48, 64, 3) for f in frames)
    assert rep.status == ve.COMPLETO and rep.reason is None
    assert (rep.frames_kept, rep.frames_consumed, rep.container_frame_count) == (40, 40, 40)
    assert rep.fps == 25.0 and rep.fps_source == "instantes" and rep.variable_fps is False
    assert (rep.first_timestamp_ms, rep.last_timestamp_ms) == (0.0, 1560.0)


@pytest.mark.parametrize("step", [2, 3])
def test_frame_step_keeps_real_indices(video, step):
    frames, rep = ve.read_all(video, frame_step=step)
    assert [f.index for f in frames] == list(range(0, 40, step))
    assert rep.frames_consumed == 40 and rep.status == ve.COMPLETO
    assert rep.fps == pytest.approx(25.0 / step) and rep.frame_step == step


def test_batches_sizes(video):
    with ve.VideoReader(video, batch_size=16) as r:
        sizes = [len(b) for b in r.batches()]
    assert sizes == [16, 16, 8]


def test_v3_truncated_video_is_reported_incomplete(video, tmp_path):
    frames, rep = ve.read_all(truncate(video, tmp_path / "t.avi"))
    assert 0 < len(frames) < 40
    assert rep.status == ve.INCOMPLETO and rep.reason == "menos_frames_que_o_cabecalho"
    assert rep.frames_consumed == len(frames) and rep.container_frame_count == 40


def test_more_frames_than_header_is_complete(anyfile):
    frames, rep = ve.read_all(anyfile, capture_factory=factory(count=3))
    assert len(frames) == 5 and rep.status == ve.COMPLETO


def test_timestamps_from_container_fps(anyfile):
    frames, rep = ve.read_all(anyfile, capture_factory=factory(stamps=[0.0] * 5, fps=20.0), frame_step=2)
    assert [f.timestamp_ms for f in frames] == [0.0, 100.0, 200.0]
    assert rep.fps == 10.0 and rep.fps_source == "fps_do_arquivo"


def test_v4_variable_fps_flagged(anyfile):
    stamps = [0.0, 33.0, 66.0, 100.0, 140.0]     # último intervalo 21% maior que a mediana
    _, rep = ve.read_all(anyfile, capture_factory=factory(stamps=stamps))
    assert rep.variable_fps is True and rep.fps == pytest.approx(4000 / 140)
    _, rep = ve.read_all(anyfile, capture_factory=factory(stamps=[0.0, 33.0, 66.0, 100.0, 136.0]))
    assert rep.variable_fps is False                # 3 ms acima da mediana de 33,5: dentro de 10%


def test_measure_fps_edges():
    assert vr.measure_fps([], 30.0, 2, vs.TIMESTAMPS_FROM_DECODER) == (15.0, "fps_do_arquivo", False)
    assert vr.measure_fps([0.0], None, 1, vs.TIMESTAMPS_FROM_DECODER) == (None, None, False)
    assert vr.measure_fps([0.0, 50.0], None, 1, vs.TIMESTAMPS_FROM_DECODER) == (20.0, "instantes", False)


def test_single_frame_without_fps(anyfile):
    frames, rep = ve.read_all(anyfile, capture_factory=factory(n=1, stamps=[0.0], fps=0.0))
    assert len(frames) == 1 and rep.fps is None and rep.status == ve.COMPLETO


def test_grab_failure_ends_reading(anyfile):
    frames, rep = ve.read_all(anyfile, capture_factory=factory(grab_fail_at=2), frame_step=3)
    # Como no legado, o grab que falha só encerra o salto; a leitura segue no próximo frame.
    assert [f.index for f in frames] == [0, 2]
    assert rep.frames_consumed == 5 and rep.status == ve.COMPLETO


def test_decoder_errors_reach_the_caller(anyfile):
    with pytest.raises(ve.VideoError) as exc:
        ve.read_all(anyfile, capture_factory=factory(raise_at=3))
    assert exc.value.code == "erro_de_leitura" and isinstance(exc.value.__cause__, RuntimeError)
    with pytest.raises(ve.VideoError) as exc:
        ve.read_all(anyfile, capture_factory=factory(stamps=[0.0, 10.0, 20.0, 20.0, 30.0]))
    assert exc.value.code == "instantes_invalidos" and exc.value.detail == "frame 3"


def test_reader_arguments_and_single_use(video):
    for kw in ({"batch_size": 0}, {"frame_step": 0}, {"max_queue": 0}):
        with pytest.raises(ValueError):
            ve.VideoReader(video, **kw)
    r = ve.VideoReader(video)
    list(r.batches())
    with pytest.raises(RuntimeError):
        list(r.batches())
    r.close()   # fechar de novo não faz mal


def test_early_stop_joins_thread_with_full_queue(video):
    r = ve.VideoReader(video, batch_size=1, max_queue=1)
    gen = r.batches()
    next(gen)
    deadline = time.monotonic() + 5
    while not r._queue.full() and time.monotonic() < deadline:
        time.sleep(0.01)
    time.sleep(3 * vr.QUEUE_POLL_S)                 # a thread espera vaga na fila cheia
    gen.close()
    assert not r._thread.is_alive() and r.report is None


def test_close_before_reading(video):
    r = ve.VideoReader(video)
    r.close()
    assert r._thread is None


def test_slow_decoder_is_awaited(anyfile):
    frames, rep = ve.read_all(anyfile, capture_factory=factory(on_read=lambda _p: time.sleep(2 * vr.QUEUE_POLL_S)),
                              batch_size=2)
    assert len(frames) == 5 and rep.status == ve.COMPLETO


def test_file_that_fails_on_second_open(anyfile):
    calls = []

    def flaky(_path):
        calls.append(1)
        return FakeCapture(opened=len(calls) == 1)
    with pytest.raises(ve.VideoError) as exc:
        ve.read_all(anyfile, capture_factory=flaky)
    assert exc.value.code == "formato_nao_suportado"


# --- Cancelamento (V5) ------------------------------------------------------------------------

def test_cancel_before_start(video):
    token = ve.CancelToken()
    token.cancel()
    r = ve.VideoReader(video, cancel=token)
    with pytest.raises(ve.Cancelled) as exc:
        list(r.batches())
    assert exc.value.frames_read == 0
    assert r.report.status == ve.CANCELADO and r.report.frames_consumed is None
    assert not r._thread.is_alive()


def test_cancel_mid_stream_from_another_thread(anyfile):
    token = ve.CancelToken()
    gate = threading.Event()

    def on_read(pos):
        if pos == 3:
            token.cancel()
            gate.set()
    f = factory(n=50, stamps=[float(i) for i in range(50)], on_read=on_read)
    r = ve.VideoReader(anyfile, batch_size=1, max_queue=100, cancel=token, capture_factory=f)
    got = []
    with pytest.raises(ve.Cancelled):
        for batch in r.batches():
            got.extend(batch)
            gate.wait(1.0)
    assert len(got) <= 4 and r.report.status == ve.CANCELADO
    assert not r._thread.is_alive()
    assert f.made[-1].pos <= 4                       # a thread parou de decodificar ao ver o cancelamento


class ScriptedToken(ve.CancelToken):
    def __init__(self, answers):
        super().__init__()
        self.answers = list(answers)

    @property
    def cancelled(self):
        return self.answers.pop(0) if self.answers else True


def test_cancel_seen_at_end_of_stream(anyfile, monkeypatch):
    token = ScriptedToken([False, True])
    r = ve.VideoReader(anyfile, cancel=token, capture_factory=factory())
    monkeypatch.setattr(r, "_worker", lambda: r._queue.put(("end", 5)))
    with pytest.raises(ve.Cancelled):
        list(r.batches())
    assert r.report.status == ve.CANCELADO


def test_cancel_token_helpers():
    t = ve.CancelToken()
    t.raise_if_cancelled(3)
    assert not t.cancelled
    t.cancel()
    with pytest.raises(ve.Cancelled) as exc:
        t.raise_if_cancelled(3)
    assert exc.value.frames_read == 3 and "3" in str(exc.value)


# --- Envelope de features (V7, V8) ------------------------------------------------------------

SHA_A = "a" * 64
SHA_B = "b" * 64


def key(**kw):
    base = {"video_sha256": SHA_A, "model_sha256": SHA_B, "code_version": "0.1.0", "params": {"frame_step": 1}}
    base.update(kw)
    return ve.FeatureKey(**base)


def test_file_sha256(video):
    assert ve.file_sha256(video) == hashlib.sha256(video.read_bytes()).hexdigest()
    token = ve.CancelToken()
    token.cancel()
    with pytest.raises(ve.Cancelled):
        ve.file_sha256(video, token)


def test_feature_key_validation_and_digest():
    for kw in ({"video_sha256": "A" * 64}, {"model_sha256": "yolo26"}, {"code_version": ""}):
        with pytest.raises(ValueError):
            key(**kw)
    assert key().digest() == key().digest()
    assert key().digest() != key(params={"frame_step": 2}).digest()
    assert key().digest() != key(model_sha256="c" * 64).digest()


def test_envelope_round_trip_and_determinism():
    payload = {"fps": 29.97, "aka": [{"x": 0.1, "y": None}], "n": 3, "nome_lutador": "Aka"}
    blob = ve.encode(key(), payload)
    assert blob == ve.encode(key(), payload)
    assert ve.decode(blob, key()) == payload


@pytest.mark.parametrize("payload", [
    {"video_path": "C:/videos/joao.mp4"},
    {"frames": [{"meta": {"FileName": "x"}}]},
    {"a": ({"path": "/tmp/x"},)},
])
def test_envelope_refuses_file_identifiers(payload):
    with pytest.raises(ve.FeatureError) as exc:
        ve.encode(key(), payload)
    assert exc.value.code == "chave_identifica_arquivo"
    with pytest.raises(ve.FeatureError):
        ve.encode(key(params={"source_path": "x"}), {})


@pytest.mark.parametrize("payload", [{"s": {1, 2}}, {"v": float("nan")}])
def test_envelope_refuses_non_json(payload):
    with pytest.raises(ve.FeatureError) as exc:
        ve.encode(key(), payload)
    assert exc.value.code == "payload_nao_serializavel"


def test_decode_errors():
    def code(data, k=None):
        with pytest.raises(ve.FeatureError) as exc:
            ve.decode(data, k or key())
        return exc.value.code
    assert code(b"lixo") == "envelope_ilegivel"
    assert code(gzip.compress(pickle.dumps({"envelope": ve.ENVELOPE_VERSION}))) == "envelope_ilegivel"
    assert code(gzip.compress(b"[1, 2]")) == "versao_desconhecida"
    assert code(gzip.compress(b'{"envelope": "feature-envelope.v0"}')) == "versao_desconhecida"
    assert code(ve.encode(key(), {}), key(code_version="0.2.0")) == "chave_diferente"
    doc = {"envelope": ve.ENVELOPE_VERSION, "key": key().as_dict(), "key_digest": "0" * 64, "payload": {}}
    assert code(gzip.compress(vf.json.dumps(doc).encode())) == "chave_diferente"
    doc["key_digest"] = key().digest()
    doc["payload"] = [1]
    assert code(gzip.compress(vf.json.dumps(doc).encode())) == "payload_invalido"


# --- Diferencial contra o legado --------------------------------------------------------------

@pytest.fixture(scope="module")
def legacy_reader():
    if str(LEGACY_ROOT) not in sys.path:
        sys.path.insert(0, str(LEGACY_ROOT))
    try:
        from src.pipeline import AsyncVideoBatchReader  # type: ignore[import-not-found]
    except ImportError as exc:  # pragma: no cover - depende do ambiente
        pytest.skip(f"legado indisponível: {exc}")
    return AsyncVideoBatchReader


def legacy_frames(cls, path, **kw):
    r = cls(str(path), **kw)
    out = []
    while True:
        b = r.read_batch()
        if not b:
            break
        out.extend(b)
    r.stop()
    return r, out


@pytest.mark.legacy
@pytest.mark.parametrize("step,batch", [(1, 1), (1, 7), (2, 64), (3, 5)])
def test_frames_identical_to_legacy(legacy_reader, tmp_path, step, batch):
    path = make_video(tmp_path / "d.avi", n=37, fps=30.0, size=(96, 64), seed=step)
    old, old_frames = legacy_frames(legacy_reader, path, batch_size=batch, frame_step=step)
    frames, rep = ve.read_all(path, batch_size=batch, frame_step=step)
    assert len(frames) == len(old_frames) == old.total_frames + (1 if 37 % step else 0)
    assert all(np.array_equal(a.image, b) for a, b in zip(frames, old_frames))
    assert rep.fps == pytest.approx(old.fps) and (old.width, old.height) == (96, 64)


@pytest.mark.legacy
def test_v3_legacy_reads_truncated_video_as_complete(legacy_reader, video, tmp_path):
    path = truncate(video, tmp_path / "t.avi")
    old, old_frames = legacy_frames(legacy_reader, path)
    assert old.error is None and old.total_frames == 40 and len(old_frames) < 40
    frames, rep = ve.read_all(path)
    assert len(frames) == len(old_frames) and rep.status == ve.INCOMPLETO
    assert all(np.array_equal(a.image, b) for a, b in zip(frames, old_frames))


@pytest.mark.legacy
def test_v1_legacy_invents_fps_and_size(legacy_reader, anyfile, monkeypatch):
    import src.pipeline as lp  # type: ignore[import-not-found]
    monkeypatch.setattr(lp.cv2, "VideoCapture", lambda _p: FakeCapture(stamps=[0.0] * 5, fps=0.0, size=(0, 0)))
    old = legacy_reader(str(anyfile))
    old.stop()
    assert (old.fps, old.width, old.height) == (30.0, 640, 480)
    with pytest.raises(ve.VideoError):
        ve.probe(anyfile, factory(stamps=[0.0] * 5, fps=0.0, size=(0, 0)))


# --- Faixas exatas (testes de mutação) --------------------------------------------------------

def test_variable_fps_band(anyfile):
    # Intervalos 33, 33, 34 e o último variando: mediana 33,5; limite de 10% = 3,35 ms.
    _, rep = ve.read_all(anyfile, capture_factory=factory(stamps=[0.0, 33.0, 66.0, 100.0, 136.9]))
    assert rep.variable_fps is True                 # 3,4 ms
    _, rep = ve.read_all(anyfile, capture_factory=factory(stamps=[0.0, 33.0, 66.0, 100.0, 136.8]))
    assert rep.variable_fps is False                # 3,3 ms


def test_two_frames_without_container_fps(anyfile):
    meta = ve.probe(anyfile, factory(n=2, stamps=[0.0, 40.0], fps=0.0))
    assert meta.timestamp_source == vs.TIMESTAMPS_FROM_DECODER
    frames, rep = ve.read_all(anyfile, capture_factory=factory(n=2, stamps=[0.0, 40.0], fps=0.0))
    assert len(frames) == 2 and rep.fps == 25.0


def test_envelope_has_no_timestamp():
    blob = ve.encode(key(), {"a": 1})
    assert blob[4:8] == b"\x00\x00\x00\x00"         # campo de data do gzip zerado


def test_negative_container_values_are_ignored(anyfile):
    meta = ve.probe(anyfile, factory(fps=-25.0))
    assert meta.container_fps is None


def test_probe_samples_three_frames(anyfile):
    # O terceiro instante repete o segundo: os instantes do decodificador não servem.
    meta = ve.probe(anyfile, factory(stamps=[0.0, 10.0, 10.0, 20.0, 30.0]))
    assert meta.timestamp_source == vs.TIMESTAMPS_FROM_CONTAINER_FPS
