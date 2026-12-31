import cv2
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


def test_clock(tmp_path, monkeypatch):
    path = clip(tmp_path / "video.avi", 4)
    original = cv2.VideoCapture

    class Variable:
        def __init__(self, *args):
            self.cap = original(*args)
            self.times = iter([0, 100, 500, 900])

        def get(self, key):
            if key == cv2.CAP_PROP_POS_MSEC:
                return next(self.times)
            return self.cap.get(key)

        def __getattr__(self, key):
            return getattr(self.cap, key)

    monkeypatch.setattr(cv2, "VideoCapture", Variable)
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
