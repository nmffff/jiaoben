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
