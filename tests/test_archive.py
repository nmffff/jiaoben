import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from gva.archive import reopen
from gva.core import ROOT
from gva.gui import Window
from gva.jobs import digest
from gva.video import analyze, sample
from gva.workbench import Workbench


def test_restart_revocation_and_changes(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])

    def window():
        settings = QSettings(str(tmp_path / "data.ini"), QSettings.IniFormat)
        return Window(
            ROOT / "routes/demo.json",
            ROOT / "config/default.json",
            lambda: tmp_path / "results",
            settings,
        )

    source = sample(tmp_path / "media")
    out = tmp_path / "analysis"
    report = analyze(source, out)
    evidence = {p.name: digest(p) for p in out.iterdir()}
    evidence["media"] = digest(source)
    first = window()
    panel = Workbench(out, evidence, first)
    panel.submit(False)
    reference = next(out.glob("review-*/approved/review.json"))
    panel.approve.setChecked(True)
    panel.submit(True)
    file = panel.result_path.with_name("review.json")
    first.close()
    second = window()
    second.source.setText(str(source))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(file), ""))
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.Yes)
    second.open_review()
    assert second.route.text() == str(panel.result_path)
    assert second.screen.original
    second.start()
    assert second.timer.isActive()
    second.pause()
    second.resume()
    assert second.timer.isActive()
    second.pause()
    old = source.read_bytes()
    source.write_bytes(old + b"changed")
    second.resume()
    assert second.agent.state == "review_invalid" and not second.timer.isActive()
    source.write_bytes(old)
    meta = json.loads(file.read_bytes())
    for path in (
        file,
        source,
        out / "analysis.json",
        out / report["keyframes"][0]["file"],
        file.parent / "reference.jpg",
        file.parent / (meta["reference_png_sha256"] + ".png"),
        file.parent / "route.json",
        out / "route.json",
    ):
        before = path.read_bytes()
        path.write_bytes(before + b"x")
        with pytest.raises(ValueError):
            reopen(file, source, second.settings)
        second.start()
        assert not second.timer.isActive()
        path.write_bytes(before)
    assert reopen(reference, source, second.settings)[2] is None
    linked = Workbench(out, evidence, first, kind="authorized_link")
    linked.approve.setChecked(True)
    linked.submit(True)
    snapshot = linked.result_path.with_name("review.json")
    assert reopen(snapshot, source, second.settings, link_snapshot=evidence["media"])[2]
    with pytest.raises(ValueError, match="快照"):
        reopen(snapshot, source, second.settings, link_snapshot="changed")
    second.open_review(True)
    with pytest.raises(ValueError, match="撤销"):
        reopen(reference, source, second.settings)
    second.start()
    assert not second.timer.isActive()
    with pytest.raises(ValueError, match="撤销"):
        reopen(file, source, second.settings)
    assert str(source) not in (tmp_path / "data.ini").read_text()
    second.close()
    app.processEvents()
