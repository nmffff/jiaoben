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
