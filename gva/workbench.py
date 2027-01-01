"""分析产物本地复核。仅已知网格可进入模拟，参考图不自动进入训练或定位。"""

import hashlib
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp

from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from .core import Route
from .display import Preview


def checked(folder: Path, name: str, expected: str) -> bytes:
    path = folder / name
    if path.is_symlink() or path.stat().st_size > 32 * 1024**2:
        raise ValueError("文件无效或超限")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("文件在分析后发生变化")
    return data


class Workbench(QDialog):
    def __init__(self, folder: Path, evidence: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("离线复核 · 仅限已授权素材")
        self.folder, self.evidence = folder, evidence
        self.result_path = None
        report = json.loads(checked(folder, "analysis.json", evidence["analysis.json"]))
        d = report["diagnostics"]
        self.valid = (
            report["exported"]
            and not report["cuts"]
            and d["integrity"] == "consistent"
            and not any(d[k] for k in ("missing", "repeated", "backward"))
        )
        layout = QVBoxLayout(self)
        self.choices = QComboBox()
        for item in report["keyframes"]:
            name = item["file"]
            if name and re.fullmatch(r"frame-[0-9]+\.jpg", name) and name in evidence:
                self.choices.addItem(
                    f"片段 {item['segment'] + 1} · {item['seconds']:.3f} 秒 · {name}",
                    item,
                )
        self.view = Preview()
        self.view.setMinimumSize(360, 210)
        self.info = QLabel("无法验证连续网格路线，仅允许保存参考图。")
        self.info.setWordWrap(True)
        if self.valid:
            route = json.loads(checked(folder, "route.json", evidence["route.json"]))
            self.info.setText(
                f"候选网格 {route['size']} · 起点 {route['start']} · {len(route['targets'])} 个目标 · 前五个 {route['targets'][:5]}"
            )
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setMaximumHeight(90)
        if self.valid:
            self.details.setPlainText(
                "\n".join(
                    f"{i + 1} · 网格目标 {target}"
                    for i, target in enumerate(route["targets"])
                )
            )
        else:
            self.details.setPlainText(
                "需完整且时间戳可靠的连续网格录像、稳定地图和逐目标开启反馈。未知地图需独立标注与标定。"
            )
        self.approve = QCheckBox("已核对参考帧与网格路线，仅用于离线模拟")
        self.approve.setEnabled(self.valid)
        self.save = QPushButton("保存所选参考图")
        self.accept_route = QPushButton("保存复核记录并载入模拟路线")
        self.accept_route.setEnabled(False)
        self.status = QLabel()
        for w in (
            self.choices,
            self.view,
            self.info,
            self.details,
            self.approve,
            self.save,
            self.accept_route,
            self.status,
        ):
            layout.addWidget(w)
        self.choices.currentIndexChanged.connect(self.show_frame)
        self.approve.toggled.connect(self.accept_route.setEnabled)
        self.save.clicked.connect(lambda: self.submit(False))
        self.accept_route.clicked.connect(lambda: self.submit(True))
        self.show_frame()

    def frame(self):
        item = self.choices.currentData()
        if not item:
            raise ValueError("没有可用关键帧")
        name = item["file"]
        return item, checked(self.folder, name, self.evidence[name])

    def show_frame(self):
        self.view.clear()
        self.approve.setChecked(False)
        self.save.setEnabled(False)
        self.approve.setEnabled(False)
        try:
            _, raw = self.frame()
            pix = QPixmap()
            if not pix.loadFromData(raw, "JPG"):
                raise ValueError("关键帧不可读")
            self.view.setPixmap(pix)
            self.save.setEnabled(True)
            self.approve.setEnabled(self.valid)
            self.status.clear()
        except (OSError, ValueError) as exc:
            self.status.setText(str(exc))

    def submit(self, route: bool):
        try:
            if route and not (self.valid and self.approve.isChecked()):
                raise ValueError("路线未复核")
            item, raw = self.frame()
            checked(self.folder, "analysis.json", self.evidence["analysis.json"])
            with TemporaryDirectory(dir=self.folder) as tmp:
                stage = Path(tmp) / "record"
                stage.mkdir()
                (stage / "reference.jpg").write_bytes(raw)
                from PySide6.QtGui import QImage

                image = QImage.fromData(raw, "JPG").convertToFormat(
                    QImage.Format_Grayscale8
                )
                png = stage / "reference.png"
                if not image.save(str(png), "PNG"):
                    raise ValueError("参考图保存失败")
                png_hash = hashlib.sha256(png.read_bytes()).hexdigest()
                png.rename(stage / (png_hash + ".png"))
                if route:
                    (stage / "route.json").write_bytes(
                        checked(self.folder, "route.json", self.evidence["route.json"])
                    )
                    Route.load(stage / "route.json")
                record = dict(
                    source_sha256=self.evidence["media"],
                    analysis_sha256=self.evidence["analysis.json"],
                    seconds=item["seconds"],
                    segment=item["segment"],
                    reference_sha256=self.evidence[item["file"]],
                    simulation_only=True,
                    reference_png_sha256=png_hash,
                    map_calibrated=False,
                    route_sha256=self.evidence["route.json"] if route else None,
                )
                (stage / "review.json").write_text(
                    json.dumps(record, indent=2), encoding="utf8"
                )
                dest = Path(mkdtemp(prefix="review-", dir=self.folder)) / "approved"
                stage.rename(dest)
            self.status.setText(f"已保存至 {dest.parent.name}/approved")
            if route:
                self.result_path = dest / "route.json"
                self.accept()
        except (ValueError, OSError, KeyError) as exc:
            self.status.setText(str(exc))
