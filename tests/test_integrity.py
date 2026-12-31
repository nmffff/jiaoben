from pathlib import Path
from time import monotonic, sleep

import av
import numpy as np

from gva.decoder import Diagnostics, replay
from gva.video import analyze


def recording(path: Path, live=False):
    with av.open(
        str(path), "w", format="matroska", options={"live": "1"} if live else {}
    ) as output:
        tracks = [output.add_stream("mpeg4", rate=10) for _ in range(2)]
        for track in tracks:
            track.width, track.height = 96, 64
            track.pix_fmt = "yuv420p"
            track.codec_context.gop_size = 10
        for i in range(120):
            for j, track in enumerate(tracks):
                if not j and i >= 80:
                    continue
                f = av.VideoFrame.from_ndarray(
                    np.full((64, 96, 3), i, np.uint8), format="bgr24"
                )
                f.pts = i
                output.mux(track.encode(f))
        for track in tracks:
            output.mux(track.encode())
    return path


def test_multitrack(tmp_path):
    path = recording(tmp_path / "双轨.mkv")
    stats = Diagnostics()
    assert sum(1 for _ in replay(path, diagnostics=stats)) == 80
    assert stats.declared_seconds == 8 and stats.integrity == "consistent"
    data = path.read_bytes()
    path.write_bytes(data[: len(data) // 2])
    result = analyze(path, tmp_path / "out")
    assert result["diagnostics"]["integrity"] == "suspect"
    assert not result["exported"]


def test_no_metadata(tmp_path):
    path = recording(tmp_path / "live.mkv", True)
    result = analyze(path, tmp_path / "out")
    assert result["diagnostics"]["integrity"] == "unknown"
    assert not result["exported"]
    stats = Diagnostics()
    reference = next(img for t, img in replay(path) if t >= 6.31)
    t, img = next(replay(path, start=6.31, diagnostics=stats))
    assert stats.fallback == 1
    assert t == 6.4 and np.array_equal(reference, img)


def test_prior_bad_pts(tmp_path, monkeypatch):
    from fractions import Fraction
    from types import SimpleNamespace

    from gva import decoder

    path = recording(tmp_path / "错时.mkv")
    original = decoder.audit_prefix

    def faulty(packets, *args):
        def altered():
            for i, packet in enumerate(packets):
                if i == 6:
                    yield SimpleNamespace(
                        pts=450,
                        stream=packet.stream,
                        time_base=Fraction(1, 1000),
                        size=1,
                        is_corrupt=False,
                        is_keyframe=False,
                    )
                else:
                    yield packet

        return original(altered(), *args)

    monkeypatch.setattr(decoder, "audit_prefix", faulty)
    d = Diagnostics()
    assert next(replay(path, start=6.31, diagnostics=d))[0] == 6.4
    assert d.fallback == 1 and d.indexed == 0


def blocked(path, *args):
    path.touch()
    sleep(30)


def test_interrupt_blocked_decoder(monkeypatch, tmp_path):
    from gva import player

    monkeypatch.setattr(player, "_decode", blocked)
    marker = tmp_path / "ready"
    worker = player.Decoder(marker, 0)
    worker.start()
    try:
        deadline = monotonic() + 15
        while not marker.exists() and monotonic() < deadline:
            sleep(0.02)
        assert marker.exists()
    finally:
        worker.cancel.set()
        assert worker.wait(3000)
