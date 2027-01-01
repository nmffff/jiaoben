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


def test_guarded_route(tmp_path, monkeypatch):
    import sys

    from main import main

    calls = []

    def capture(self, title):
        calls.append(title)
        return "active", np.zeros((64, 64, 3), np.uint8)

    monkeypatch.setattr(Monitor, "capture", capture)
    cancel = tmp_path / "stop"
    args = [
        "main",
        "--guard-simulation",
        "fixture",
        "--cancel-file",
        str(cancel),
        "--out",
        str(tmp_path / "run"),
    ]
    monkeypatch.setattr(sys, "argv", args)
    with pytest.raises(SystemExit):
        main()
    assert not calls
    args.append("--allow-read-only-capture")
    with pytest.raises(SystemExit):
        main()
    args.extend(["--capture-pid", "177"])
    assert not calls

    def interrupted(self, title):
        cancel.touch()
        return capture(self, title)

    monkeypatch.setattr(Monitor, "capture", interrupted)
    assert main() == 1
    import json

    report = json.loads((tmp_path / "run/report.json").read_bytes())
    assert report["state"] == "cancelled" and not report["actions"]
    assert calls == ["fixture"] and not (tmp_path / "run/last.png").exists()


def test_guard_cancels_delayed_motion():
    from types import SimpleNamespace

    from gva.capture import guarded_simulation
    from gva.core import create

    agent = create()
    agent.port.latency = 2
    agent.config["interval_ms"] = 1
    frames = iter([("active", np.zeros((10, 10, 3))), ("unfocused", None)])
    guarded_simulation(
        agent,
        "fixture",
        lambda: False,
        monitor=SimpleNamespace(capture=lambda _: next(frames)),
    )
    assert agent.state == "safety_stop" and agent.port.queued is None
    assert agent.actions[-1]["event"] == "unfocused"


def test_owner_and_window_pinned():
    from ctypes import wintypes
    from types import SimpleNamespace

    ids = iter([23, 42, 42, 23])

    def owner(hwnd, output):
        output._obj.value = next(ids)
        return 1

    api = SimpleNamespace(GetWindowThreadProcessId=owner)
    monitor = Monitor(expected_pid=42)
    assert not monitor.matches(api, wintypes.HWND(1))
    assert monitor.matches(api, wintypes.HWND(2))
    assert not monitor.matches(api, wintypes.HWND(3))
    assert not monitor.matches(api, wintypes.HWND(2))
