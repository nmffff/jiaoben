import cv2
import numpy as np
import pytest

from gva.core import Route, create
from gva.video import analyze, download, replay


def test_roundtrip(tmp_path):
    a = create()
    path = tmp_path / "demo.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (400, 240))
    assert writer.isOpened()
    while a.state == "running":
        a.tick()
        writer.write(a.image)
    writer.release()
    assert len(list(replay(path, start=0.1, loops=2, limit=1))) == 2
    result = analyze(path, tmp_path)
    assert result["frames"] == len(a.actions)
    assert result["exported"]
    assert Route.load(tmp_path / "route.json") == a.route
    b = create(tmp_path / "route.json")
    while b.state == "running":
        b.tick()
    assert b.results == a.results


def test_cut(tmp_path):
    path = tmp_path / "cut.avi"
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (400, 240))
    img = create().port.frame()
    for n in [0, 0, 255, 255]:
        img[:] = n
        w.write(img)
    w.release()
    report = analyze(path, tmp_path)
    assert (
        report["cuts"] == 1 and len(report["keyframes"]) == 2 and not report["exported"]
    )


def test_bad_video(tmp_path):
    with pytest.raises(ValueError):
        download("http://invalid", tmp_path)
    p = tmp_path / "bad.mp4"
    p.write_bytes(b"bad")
    with pytest.raises(ValueError):
        list(replay(p))


def clip(path, n=10):
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (400, 240))
    img = create().port.frame()
    for _ in range(n):
        w.write(img)
    w.release()
    return path


def vfr(path, stamps):
    from fractions import Fraction

    import av
    import numpy as np

    with av.open(str(path), "w") as out:
        stream = out.add_stream("mpeg4", rate=10)
        stream.width, stream.height = 96, 64
        stream.pix_fmt = "yuv420p"
        stream.codec_context.time_base = Fraction(1, 1000)
        stream.codec_context.gop_size = 10
        for i, t in enumerate(stamps):
            frame = av.VideoFrame.from_ndarray(
                np.full((64, 96, 3), i % 240, np.uint8), format="bgr24"
            )
            frame.pts = t
            frame.time_base = Fraction(1, 1000)
            out.mux(stream.encode(frame))
        out.mux(stream.encode())
    return path


def test_clock(tmp_path):
    path = vfr(tmp_path / "变速 录像.mp4", [0, 100, 500, 900])
    assert [t for t, _ in replay(path, start=0.2)] == [0.5, 0.9]


def test_truncated(tmp_path):
    p = clip(tmp_path / "short.avi", 30)
    data = p.read_bytes()
    p.write_bytes(data[: len(data) // 2])
    with pytest.raises(ValueError):
        analyze(p, tmp_path)
    assert not (tmp_path / "analysis.json").exists()


def test_batch(tmp_path, monkeypatch):
    import json
    import sys

    from main import main

    p = clip(tmp_path / "video.avi", 2)
    monkeypatch.setattr(
        sys,
        "argv",
        ["main", "--analyze", "missing.avi", str(p), "--out", str(tmp_path)],
    )
    assert main() == main() == 1
    batches = list(tmp_path.glob("batch-*"))
    assert len(batches) == 2
    for folder in batches:
        fail, ok = json.loads((folder / "batch.json").read_text())
        assert "error" in fail and ok["frames"] == 2
        with pytest.raises(FileExistsError):
            analyze(p, folder / "1")


def test_indexed_vfr(tmp_path):
    import numpy as np

    from gva.decoder import Diagnostics

    path = vfr(
        tmp_path / "indexed.mp4", [i * 100 + (i // 30) * 700 for i in range(650)]
    )
    reference = [(t, img) for t, img in replay(path) if t >= 72.6][:3]
    stats = Diagnostics()
    actual = list(replay(path, start=72.6, limit=3, diagnostics=stats))
    assert len(actual) == len(reference) == 3
    assert stats.indexed == 1 and stats.decoded < 30
    for (t, img), (expected, ref) in zip(actual, reference, strict=True):
        assert t == expected and np.array_equal(img, ref)


def test_clock_repair():
    from gva.decoder import Diagnostics, timestamp

    stats = Diagnostics()
    previous = None
    times = []
    for raw in [None, 0.0, -1, 0.1, float("nan"), 1.0]:
        previous = timestamp(raw, previous, 0.1, stats)
        times.append(previous)
    assert times == pytest.approx([0, 0.1, 0.2, 0.3, 0.4, 1])
    assert (stats.missing, stats.repeated, stats.backward) == (3, 1, 1)


def test_cancel_wait(tmp_path, monkeypatch):
    from gva import decoder

    sleeps = []
    monkeypatch.setattr(decoder.time, "sleep", sleeps.append)
    with pytest.raises(InterruptedError):
        list(
            replay(
                clip(tmp_path / "slow.avi"), speed=0.001, cancel=lambda: bool(sleeps)
            )
        )
    assert sleeps == [0.025]


def test_budget(tmp_path, monkeypatch):
    from gva import video

    path = clip(tmp_path / "input.avi")
    monkeypatch.setattr(video, "MAX_IMAGES", 1)
    report = analyze(path, tmp_path / "ok")
    assert report["skipped_images"] == 1 and not report["image_bytes"]
    monkeypatch.setattr(video, "MAX_RECORDS", 1)
    with pytest.raises(ValueError, match="预算"):
        analyze(path, tmp_path / "over")
    assert not list((tmp_path / "over").iterdir())


def test_disk(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from gva import video

    monkeypatch.setattr(video.shutil, "disk_usage", lambda _: SimpleNamespace(free=1))
    with pytest.raises(ValueError, match="磁盘"):
        analyze(clip(tmp_path / "x.avi"), tmp_path / "out")
    assert not list((tmp_path / "out").iterdir())


def test_index_fallback(tmp_path):
    from gva.decoder import Diagnostics

    stats = Diagnostics()
    with pytest.raises(ValueError, match="指定位置"):
        list(replay(clip(tmp_path / "x.avi"), start=100, diagnostics=stats))
    assert stats.fallback == 1


@pytest.mark.parametrize("mode", ["stop", "short", "oversize", "ok"])
def test_download(tmp_path, monkeypatch, mode):
    from io import BytesIO
    from types import SimpleNamespace

    from gva import video

    data = BytesIO(b"sample")
    data.headers = {"Content-Length": str({"short": 7, "oversize": 2**30}.get(mode, 6))}
    monkeypatch.setattr(
        video, "build_opener", lambda _: SimpleNamespace(open=lambda *a, **kw: data)
    )

    def fetch():
        return download(
            "https://example.invalid/test",
            tmp_path,
            lambda: mode == "stop" and data.tell() > 0,
        )

    if mode == "ok":
        assert fetch().read_bytes() == b"sample"
    else:
        with pytest.raises(InterruptedError if mode == "stop" else ValueError):
            fetch()
        assert not list(tmp_path.iterdir())


def test_cancel_analysis(tmp_path):
    def cancel():
        return any(tmp_path.glob("result/*/frame-*.jpg"))

    with pytest.raises(InterruptedError):
        analyze(clip(tmp_path / "cancel.avi"), tmp_path / "result", cancel=cancel)
    assert not list((tmp_path / "result").iterdir())


def test_truncated_without_count(tmp_path):
    from gva.decoder import Diagnostics

    path = vfr(tmp_path / "无帧数.mkv", range(0, 10000, 100))
    stats = Diagnostics()
    assert sum(1 for _ in replay(path, diagnostics=stats)) == 100
    assert stats.expected == 0 and not stats.duration_warning
    data = path.read_bytes()
    path.write_bytes(data[: len(data) // 2])
    report = analyze(path, tmp_path / "result")
    d = report["diagnostics"]
    assert d["duration_warning"] and d["observed_seconds"] < d["declared_seconds"]
    assert not report["exported"]


def test_stop_subprocess(tmp_path):
    from threading import Event

    from gva.jobs import analyze_job

    class Stop(Event):
        def wait(self, timeout=None):
            self.set()
            return True

    out = tmp_path / "output"
    with pytest.raises(InterruptedError):
        analyze_job(str(clip(tmp_path / "test.avi")), out, (10, 6), Stop())
    assert not list(out.iterdir())


def test_bad_subprocess(tmp_path):
    from threading import Event

    from gva.jobs import analyze_job

    out = tmp_path / "output"
    with pytest.raises(ValueError, match="FileNotFoundError"):
        analyze_job(str(tmp_path / "missing.avi"), out, (10, 6), Event())
    assert not list(out.iterdir())


@pytest.mark.parametrize(
    "shape", [(1920, 1080), (2560, 1600), (3840, 2160), (2001, 1241)]
)
def test_sparse_grid_prefilter(shape):
    from gva.core import COLORS, MARK, create, observe
    from gva.video import _plausible_grid

    agent = create()
    agent.tick()
    frame = cv2.resize(agent.image, shape, interpolation=cv2.INTER_NEAREST)
    assert observe(frame, agent.route.size) is not None
    assert _plausible_grid(frame, agent.route.size)
    assert not _plausible_grid(np.zeros_like(frame), agent.route.size)
    rng = np.random.default_rng(114)
    for delta in (0, 54, 56, 60, 62, 72):
        frame[:] = COLORS[0]
        col, row = rng.integers(0, 10), rng.integers(0, 6)
        x, y = (
            int((40 * col + 8) * shape[0] / 400),
            int((40 * row + 8) * shape[1] / 240),
        )
        frame[y : y + 14, x : x + 14] = [MARK[0] - delta, MARK[1], MARK[2]]
        assert bool(observe(frame, (10, 6))) == (delta <= 55)
        assert _plausible_grid(frame, (10, 6)) == (delta <= 65)
