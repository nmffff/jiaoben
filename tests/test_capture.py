import numpy as np
import pytest

from gva.capture import Monitor, region


def test_region():
    assert region((-1200, 20, 1000, 800), (0.1, 0.2, 0.8, 1)) == (-1100, 180, -400, 820)
    with pytest.raises(ValueError):
        region((0, 0, 1, 1), (0, 0, 2, 1))


def test_freeze():
    m = Monitor()
    img = np.zeros((180, 320, 3), np.uint8)
    assert m.classify(img, 0) == "active"
    assert m.classify(img, 3) == "frozen"
    assert m.classify(None, 4) == "lost"
    assert m.classify(img, 9) == "active"


@pytest.mark.parametrize(
    "status", ["lost", "unfocused", "geometry_changed", "frozen", "unknown"]
)
def test_status_cancels_due_action(status):
    from gva.core import create

    agent = create()
    agent.port.latency = 1
    agent.tick()
    assert agent.port.queued
    before = agent.port.pos
    agent.tick(observation_status=status)
    agent.tick()
    assert agent.state == "safety_stop" and agent.port.pos == before
    assert agent.port.queued is None and agent.port.tick_index == 1
    assert agent.actions[-1]["event"] == status


def test_geometry_during_capture(monkeypatch):
    from types import SimpleNamespace

    from gva import capture

    api = SimpleNamespace(
        FindWindowW=lambda *_: 1,
        GetForegroundWindow=lambda: 1,
        IsIconic=lambda *_: False,
        SetThreadDpiAwarenessContext=lambda *_: 1,
    )
    monkeypatch.setattr(capture, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(capture.ctypes, "WinDLL", lambda *_a, **_k: api, raising=False)
    boxes = iter([(0, 0, 120, 80), (30, 10, 120, 80)])
    monkeypatch.setattr(capture, "client_box", lambda *_: next(boxes))
    monkeypatch.setattr(
        capture.ImageGrab, "grab", lambda **_: SimpleNamespace(size=(120, 80))
    )
    assert Monitor().capture("synthetic") == ("geometry_changed", None)
