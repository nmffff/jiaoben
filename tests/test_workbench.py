import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from gva.core import ROOT
from gva.gui import Window
from gva.jobs import digest
from gva.video import sample
from gva.workbench import Workbench


def test_authorized_review(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    path = sample(tmp_path / "授权示例")
    out = tmp_path / "out"
    w = Window(ROOT / "routes/demo.json", ROOT / "config/default.json", lambda: out)
    w.source.setText(str(path))
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.No)
    w.analysis()
    assert w.worker is None
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.Yes)
    w.analysis()
    assert w.worker.wait(60000)
    app.processEvents()
    assert w.use_result.text() == "复核关键帧"

    def review():
        d = app.activeModalWidget()
        if isinstance(d, Workbench):
            d.choices.setCurrentIndex(1)
            d.approve.setChecked(True)
            d.accept_route.click()
            if not d.result_path:
                d.reject()

    QTimer.singleShot(20, review)
    w.use_result.click()
    approved = next(out.glob("review-*/approved"))
    record = json.loads((approved / "review.json").read_bytes())
    assert record["source_sha256"] == digest(path)
    assert record["reference_sha256"] == digest(approved / "reference.jpg")
    assert record["seconds"] > 0
    assert (
        digest(approved / (record["reference_png_sha256"] + ".png"))
        == record["reference_png_sha256"]
    )
    assert w.route.text() == str(approved / "route.json")
    w.start()
    for _ in range(60):
        if w.timer.isActive():
            w.step()
    assert w.count == 3
    evidence = w.worker.evidence
    d = Workbench(out, evidence)
    d.approve.setChecked(True)
    (out / "route.json").write_bytes(b"{}")
    d.accept_route.click()
    assert d.result_path is None and "变化" in d.status.text()
    d.close()
    report = json.loads((out / "analysis.json").read_bytes())
    report["exported"] = False
    (out / "analysis.json").write_text(json.dumps(report))
    evidence["analysis.json"] = digest(out / "analysis.json")
    d = Workbench(out, evidence)
    assert not d.approve.isEnabled() and not d.accept_route.isEnabled()
    d.save.click()
    assert len(list(out.glob("review-*/approved/reference.jpg"))) == 2
    d.close()
    w.close()
