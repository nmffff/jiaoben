import multiprocessing as mp
import os
import time
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from gva.core import ROOT
from gva.gui import Window
from gva.preview import H, Latest, PreviewDialog, W, visible


def test_preview():
    app = QApplication.instance() or QApplication([])
    panel = PreviewDialog()
    panel.open_fixture()
    assert panel.process is None
    panel.process = SimpleNamespace(pid=55, is_alive=lambda: True)
    panel.identity = None
    panel.deadline = time.monotonic() + 1
    panel.messages = Latest(mp.get_context("spawn"))
    for state in ("可见", "失焦", "可能遮挡"):
        panel.messages.put(55, 33, time.monotonic(), state, bytes(W * H * 3))
        panel.poll()
        assert (panel.view.original is not None) == (state == "可见")
    panel.process = SimpleNamespace(
        pid=55, is_alive=lambda: True, join=lambda _: None, kill=lambda: None
    )
    panel.stop = mp.Event()
    panel.deadline = 0
    panel.poll()
    assert panel.process is None and panel.status.text() == "捕获超时"
    panel.close()
    app.processEvents()


def test_overlap():
    def owner(h, p):
        p._obj.value = 42
        return True

    def box(h, p):
        p._obj.bottom = p._obj.right = 80
        return True

    api = SimpleNamespace(
        GetWindowThreadProcessId=owner,
        GetForegroundWindow=lambda: 11,
        IsIconic=lambda _: False,
        IsWindowVisible=lambda _: True,
        GetWindowRect=box,
        GetWindow=lambda *_: 22,
    )
    assert visible(api, 11, 42) == "可能遮挡"
    api.GetWindowRect = lambda h, p: box(h, p) if h.value == 11 else True
    assert visible(api, 11, 42) == "可能遮挡"
    assert visible(api, 11, 43) == "身份变化"
    api.GetWindow = lambda *_: 0
    assert visible(api, 11, 42) == "可见"


def test_settings(tmp_path):
    app = QApplication.instance() or QApplication([])
    path = str(tmp_path / "settings.ini")

    def window():
        return Window(
            ROOT / "routes/demo.json",
            ROOT / "config/default.json",
            lambda: tmp_path,
            QSettings(path, QSettings.IniFormat),
        )

    first = window()
    first.speed.setValue(917)
    first.source.setText("private")
    first.save_settings()
    first.close()
    second = window()
    assert second.speed.value() == 917 and second.source.text() == ""
    assert second.settings.allKeys() == ["interval"]
    second.close()
    app.processEvents()


def test_layout_invalidates():
    from gva.preview import layout_key

    app = QApplication.instance() or QApplication([])
    panel = PreviewDialog()
    key = layout_key(panel)
    panel.resize(panel.width() + 80, panel.height())
    assert key != layout_key(panel)
    panel.process = SimpleNamespace(
        pid=55, is_alive=lambda: True, join=lambda _: None, kill=lambda: None
    )
    panel.stop = mp.Event()
    panel.messages = Latest(mp.get_context("spawn"))
    panel.deadline = time.monotonic() + 1
    panel.identity = None
    panel.consent.setChecked(True)
    for state in ("可见", "布局变化"):
        panel.messages.put(55, 33, time.monotonic(), state, bytes(W * H * 3))
        panel.poll()
        assert (panel.view.original is not None) == (state == "可见")
    assert panel.process is None and not panel.consent.isChecked()
    panel.close()
    app.processEvents()


def test_exit_during_receive():
    app = QApplication.instance() or QApplication([])
    panel = PreviewDialog()
    alive = iter([True, False, False, False])
    panel.process = SimpleNamespace(
        pid=55, is_alive=lambda: next(alive), join=lambda _: None, close=lambda: None
    )
    panel.stop = mp.Event()
    panel.messages = Latest(mp.get_context("spawn"))
    panel.identity = 33
    panel.deadline = time.monotonic() + 1
    panel.consent.setChecked(True)
    panel.messages.put(55, 33, time.monotonic(), "可见", bytes(W * H * 3))
    panel.poll()
    assert panel.process is None and panel.identity is None
    assert panel.view.original is None and not panel.consent.isChecked()
    panel.close()
    app.processEvents()


def test_reused_handle_new_pid_requires_fresh_consent():
    """原窗口仍显示时，同一 HWND 的新 PID 不得沿用旧许可。"""
    app = QApplication.instance() or QApplication([])
    panel = PreviewDialog()
    panel.stop = mp.Event()
    panel.process = SimpleNamespace(
        pid=55,
        is_alive=lambda: not panel.stop.is_set(),
        join=lambda _: None,
        close=lambda: None,
    )
    channel = Latest(mp.get_context("spawn"))
    panel.messages = channel
    panel.identity = None
    panel.consent.setChecked(True)
    panel.deadline = time.monotonic() + 1
    panel.timer.start(125)
    try:
        channel.put(55, 33, time.monotonic(), "可见", bytes(W * H * 3))
        panel.poll()
        assert panel.identity == 33 and panel.view.original is not None
        channel.put(56, 33, time.monotonic(), "可见", b"\xff" * (W * H * 3))
        panel.poll()
        assert panel.status.text() == "身份变化，需重新授权"
        assert panel.stop.is_set() and not panel.timer.isActive()
        assert panel.process is panel.messages is panel.identity is None
        assert not panel.consent.isChecked() and panel.view.original is None
        channel.put(55, 33, time.monotonic(), "可见", bytes(W * H * 3))
        panel.poll()
        assert panel.view.original is None
        panel.open_fixture()
        assert panel.process is None and panel.status.text() == "请先确认本次只读许可"
    finally:
        panel.close()
        app.processEvents()
