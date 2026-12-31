import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from gva.core import ROOT
from gva.gui import Window


def test_controls(tmp_path):
    app = QApplication.instance() or QApplication([])
    w = Window(
        ROOT / "routes/demo.json", ROOT / "config/default.json", lambda: tmp_path
    )
    w.show()
    app.processEvents()
    w.start()
    w.step()
    w.pause()
    assert not w.timer.isActive()
    w.resume()
    assert w.timer.isActive()
    QTest.keyClick(w, Qt.Key_Escape)
    assert w.agent.state == "stopped" and (tmp_path / "report.json").exists()
    w.start()
    for _ in range(50):
        if w.timer.isActive():
            w.step()
    assert w.count == 3 and not w.timer.isActive()
    w.close()


def test_player(tmp_path):
    import cv2

    from gva.core import create
    from gva.player import Player

    app = QApplication.instance() or QApplication([])
    p = tmp_path / "sample.avi"
    w = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"MJPG"), 10, (400, 240))
    for _ in range(12):
        w.write(create().port.frame())
    w.release()
    player = Player(p)
    player.show()
    player.toggle_play()

    def until(predicate):
        for _ in range(200):
            app.processEvents()
            if predicate():
                return
            QTest.qWait(10)
        raise AssertionError("回放超时")

    try:
        until(lambda: player.stamp == 0)
        player.single()
        until(lambda: player.stamp == 0.1)
        player.offset.setValue(0.5)
        player.restart()
        until(lambda: player.stamp == 0.5)
        player.speed.setCurrentIndex(5)
        player.toggle_play()
        until(lambda: player.stamp > 0.5)
    finally:
        QTest.keyClick(player, Qt.Key_Escape)
        until(lambda: not player.isVisible() and not player.worker.isRunning())


def test_example(tmp_path):
    tmp_path = tmp_path / "星轨 回放 ①"
    tmp_path.mkdir()
    from pathlib import Path

    from gva.core import Route

    app = QApplication.instance() or QApplication([])
    w = Window(
        ROOT / "routes/demo.json", ROOT / "config/default.json", lambda: tmp_path
    )
    w.example()
    assert Path(w.source.text()).is_file()
    w.analysis()
    assert w.worker.wait(30000)
    app.processEvents()
    assert w.use_result.isEnabled()
    w.use_result.click()
    assert Path(w.route.text()) == tmp_path / "route.json"
    assert Route.load(Path(w.route.text())) == Route.load(ROOT / "routes/demo.json")
    w.source.clear()
    assert not w.use_result.isEnabled()
    w.close()


def test_small_desktop(tmp_path):
    app = QApplication.instance() or QApplication([])
    w = Window(
        ROOT / "routes/demo.json", ROOT / "config/default.json", lambda: tmp_path
    )
    w.show()
    try:
        app.processEvents()
        w.start()
        w.step()
        w.pause()
        for width, height in [(900, 680), (780, 530), (960, 700)]:
            w.resize(width, height)
            app.processEvents()
            pix = w.screen.pixmap().deviceIndependentSize()
            assert (
                pix.width() <= w.screen.width() + 1
                and pix.height() <= w.screen.height() + 1
            )
            assert w.height() <= height and w.width() <= width
            assert w.rect().contains(w.use_result.geometry())
    finally:
        w.close()
