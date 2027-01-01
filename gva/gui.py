from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QProgressDialog,
    QPushButton,
    QSpinBox,
    QWidget,
)

from .core import ROOT, create
from .display import Preview, follow_screen
from .jobs import analyze_job, digest
from .player import Decoder, Player
from .recovery import attach
from .video import sample


class Worker(QThread):
    done = Signal(str)
    exported = Signal(str)

    def __init__(self, src, folder, size):
        super().__init__()
        self.src, self.folder, self.size = src, folder, size
        self.cancel = Event()

    def run(self):
        try:
            r = analyze_job(self.src, self.folder, self.size, self.cancel)
            self.evidence = r["evidence"]
            self.exported.emit(str(self.folder / "route.json"))
            d = r["diagnostics"]
            self.done.emit(
                f"时间戳修正 {d['missing'] + d['repeated'] + d['backward']} · 未保存缩略图 {r['skipped_images']} · "
                + (
                    {"unknown": "完整性未知 · ", "suspect": "时长或帧数异常 · "}.get(
                        d["integrity"], ""
                    )
                )
                + f"共 {r['frames']} 帧 · 切镜 {r['cuts']} · 路线{'已导出' if r['exported'] else '未确认'} · {self.folder}"
            )
        except InterruptedError:
            self.done.emit("分析停止")
        except ValueError as exc:
            self.done.emit(f"分析失败 · {exc}")
        except Exception as e:
            self.done.emit(f"分析失败 {type(e).__name__}，请检查格式、网络及文件权限")


class Window(QWidget):
    def __init__(self, route, config, output, settings=None):
        super().__init__()
        self.config, self.output = config, output
        self.settings = settings
        self.review_file = None
        self.initial_route = route
        self.agent = self.worker = None
        self.example_path = None
        self.setWindowTitle("GameVisionAgent · 离线实验室")
        self.resize(900, 700)
        self.setStyleSheet("""QWidget{background:#101924;color:#e2edf7;font:15px "Microsoft YaHei UI"}
        QPushButton,QComboBox,QSpinBox,QLineEdit,QPlainTextEdit{padding:9px;background:#1e3042;border-radius:6px}
        QPushButton:hover{background:#306083} QProgressBar::chunk{background:#33bcb1}
        QProgressBar{background:#26384a;text-align:center}""")
        grid = QGridLayout(self)
        grid.setSpacing(12)
        grid.setContentsMargins(24, 24, 24, 24)

        def put(w, row, col, width=1):
            grid.addWidget(w, row, col, 1, width)
            return w

        def button(title, cb, row, col):
            b = put(QPushButton(title), row, col)
            b.clicked.connect(cb)
            return b

        game = put(QComboBox(), 0, 0, 2)
        game.addItem("崩坏：星穹铁道  /  仅离线模拟")
        put(QLabel("设置 · 每步毫秒"), 0, 2)
        self.speed = put(QSpinBox(), 0, 3)
        self.speed.setRange(1, 10000)
        self.speed.setValue(create(route, config).config["interval_ms"])
        if settings:
            try:
                ms = int(settings.value("interval", self.speed.value()))
                if 1 <= ms <= 10000:
                    self.speed.setValue(ms)
            except (ValueError, TypeError, OverflowError):
                pass
        self.source = put(QLineEdit(), 1, 0, 2)
        self.source.setPlaceholderText("仅输入有权使用的本地视频或 HTTPS 直链")
        button(
            "导入视频",
            lambda: self.pick(self.source, "视频 (*.avi *.mp4 *.mov *.mkv)"),
            1,
            2,
        )
        button("分析视频", self.analysis, 1, 3)
        self.route = put(QLineEdit(str(route)), 2, 0, 2)
        button("本地回放", self.play_video, 2, 2)
        button("选择路线", lambda: self.pick(self.route, "路线 (*.json)"), 2, 3)
        self.screen = put(
            Preview("合成地图预览   /   青色角色   金色目标   绿色已开"), 3, 0, 4
        )
        self.screen.setAlignment(Qt.AlignCenter)
        grid.setRowStretch(3, 1)
        self.status = put(QLabel("待命"), 4, 0, 2)
        self.progress = put(QProgressBar(), 4, 2, 2)
        button("开始任务", self.start, 5, 0).setStyleSheet("background:#126d68")
        button("暂停", self.pause, 5, 1)
        button("继续", self.resume, 5, 2)
        button("停止  Esc", self.stop, 5, 3).setStyleSheet("background:#993e51")
        self.log = put(QPlainTextEdit(), 6, 0, 4)
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(300)
        self.log.setMaximumHeight(135)
        button("生成示例视频", self.example, 7, 0)
        self.use_result = button("载入分析路线", self.load_result, 7, 1)
        self.use_result.setEnabled(False)
        self.source.textChanged.connect(lambda: self.use_result.setEnabled(False))
        button("只读测试窗口", self.preview, 7, 2)
        options = button("设置与记录", lambda: None, 7, 3)
        menu = QMenu(options)
        menu.addAction("保存步长设置", self.save_settings)
        menu.addAction("重开本机复核", self.open_review)
        menu.addAction("撤销复核许可", lambda: self.open_review(True))
        options.setMenu(menu)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.shortcut = QShortcut("Esc", self)
        self.shortcut.activated.connect(self.stop)

    def preview(self):
        from .preview import PreviewDialog

        self.pause()
        dialog = PreviewDialog(self)
        try:
            dialog.exec()
        finally:
            dialog.shutdown()
            dialog.deleteLater()

    def media_digest(self, path: Path) -> str:
        import hashlib
        from time import monotonic

        total = path.stat().st_size
        if total < 16 * 1024**2:
            return digest(path)
        progress = QProgressDialog("核对本地素材摘要…", "取消", 0, 100, self)
        progress.setWindowModality(Qt.WindowModal)
        progress.setMinimumDuration(100)
        progress.setAutoClose(False)
        value = hashlib.sha256()
        next_event = 0.0
        try:
            with path.open("rb") as stream:
                while block := stream.read(1024**2):
                    value.update(block)
                    if monotonic() >= next_event:
                        progress.setValue(min(99, stream.tell() * 100 // total))
                        QApplication.processEvents()
                        if progress.wasCanceled():
                            raise ValueError("已取消来源核对")
                        next_event = monotonic() + 0.05
            return value.hexdigest()
        finally:
            progress.close()
            progress.deleteLater()

    def open_review(self, remove=False):
        from .archive import reopen, revoke

        chosen, _ = QFileDialog.getOpenFileName(
            self, "选择本机复核记录", "", "复核记录 (review.json)"
        )
        if not chosen:
            return
        file = Path(chosen)
        try:
            if remove:
                if (
                    QMessageBox.question(
                        self,
                        "撤销",
                        "撤销本机对这份素材的全部历史复核许可？",
                        QMessageBox.Yes | QMessageBox.No,
                        QMessageBox.No,
                    )
                    == QMessageBox.Yes
                ):
                    revoke(file, self.settings)
                    self.stop()
                    self.screen.clear()
                    self.use_result.setEnabled(False)
                    self.log.appendPlainText("已撤销本机复核许可")
                return
            media = Path(self.source.text().strip())
            if not media.is_file():
                raise ValueError("请先导入对应的已授权本地视频")
            if (
                QMessageBox.question(
                    self,
                    "重开复核",
                    "确认仍有权读取所选视频并复用该记录？",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                != QMessageBox.Yes
            ):
                return
            record, image, route = reopen(
                file, media, self.settings, hash_media=self.media_digest
            )
            pix = QPixmap()
            if not pix.loadFromData(image, "PNG"):
                raise ValueError("参考图不可读")
            self.stop()
            self.screen.setPixmap(pix)
            self.review_file = file
            self.route.setText(str(file.parent / "route.json") if route else "")
            self.log.appendPlainText(
                f"已核对来源与参考图 · {record['seconds']:.3f} 秒 · "
                + ("仅网格模拟" if route else "仅参考图，无路线许可")
            )
        except (OSError, ValueError, KeyError, TypeError) as exc:
            self.screen.clear()
            self.log.appendPlainText(f"复核失败 · {exc}")

    def save_settings(self):
        if self.settings is None:
            return
        self.settings.setValue("interval", self.speed.value())
        self.settings.sync()
        self.log.appendPlainText(
            "已保存模拟步长，不保存媒体路径"
            if not self.settings.status().value
            else "无法保存设置"
        )

    def showEvent(self, event):
        super().showEvent(event)
        follow_screen(self)

    def pick(self, field, pattern):
        path, _ = QFileDialog.getOpenFileName(self, "选择文件", "", pattern)
        if path:
            field.setText(path)

    def example(self):
        try:
            path = sample(self.output() / "sample")
            self.source.setText(str(path))
            self.example_path = str(path)
            self.example_sha = digest(path)
            self.route.setText(str(ROOT / "routes/demo.json"))
            self.log.appendPlainText("示例已生成，可点本地回放或分析视频。")
        except Exception as exc:
            self.log.appendPlainText(str(exc))

    def load_result(self):
        if not self.use_result.isEnabled():
            return
        if self.direct:
            try:
                from .archive import checked

                checked(
                    self.worker.folder, "route.json", self.worker.evidence["route.json"]
                )
            except (OSError, ValueError):
                self.log.appendPlainText("候选已变化，请重新分析")
                return
        if not self.direct:
            from .workbench import Workbench

            try:
                dialog = Workbench(
                    self.worker.folder,
                    self.worker.evidence,
                    self,
                    kind="authorized_link" if "://" in self.worker.src else "local",
                )
                self.pause()
                accepted = dialog.exec()
                dialog.deleteLater()
                if not accepted or not dialog.result_path:
                    return
                self.result_path = str(dialog.result_path)
            except (OSError, ValueError, KeyError) as exc:
                self.log.appendPlainText(f"复核失败 · {exc}")
                return
        self.review_file = (
            None if self.direct else Path(self.result_path).with_name("review.json")
        )
        self.route.setText(self.result_path)
        self.log.appendPlainText("已载入分析路线，下次开始任务生效。")

    def ready(self, path: str):
        if (
            self.sender() is self.worker
            and self.source.text().strip() == self.worker.src
        ):
            self.direct = (
                self.worker.src == self.example_path
                and self.worker.evidence["media"] == self.example_sha
                and "route.json" in self.worker.evidence
            )
            self.use_result.setText("载入分析路线" if self.direct else "复核关键帧")
            self.result_path = path
            self.use_result.setEnabled(True)

    def play_video(self):
        path = Path(self.source.text().strip())
        if not path.is_file():
            self.log.appendPlainText("请先导入本地视频")
            return
        self.pause()
        player = Player(path, self)
        player.exec()
        player.deleteLater()

    def analysis(self):
        if self.worker and self.worker.isRunning():
            return
        try:
            src = self.source.text().strip()
            if not src:
                raise ValueError("请先选择已授权素材")
            if (
                src != self.example_path or digest(Path(src)) != self.example_sha
            ) and QMessageBox.question(
                self,
                "素材许可",
                "确认有权读取和分析素材？保存参考图或路线会同时登记本机离线复核摘要，可在设置与记录中撤销。",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            ) != QMessageBox.Yes:
                return
            size = create(
                Path(self.route.text()) if self.route.text() else self.initial_route,
                self.config,
            ).route.size
            self.worker = Worker(self.source.text().strip(), self.output(), size)
            self.use_result.setEnabled(False)
            self.worker.exported.connect(self.ready)
            self.worker.done.connect(self.log.appendPlainText)
            self.worker.start()
            self.log.appendPlainText("正在分析视频…")
        except Exception as e:
            self.log.appendPlainText(str(e))

    def validated_route(self, path: Path) -> tuple[dict, bytes]:
        from .archive import reopen

        if not self.review_file or path != self.review_file.with_name("route.json"):
            raise ValueError("请通过设置与记录重开复核")
        snapshot = None
        if self.source.text().strip().startswith("https://"):
            if (
                not self.worker
                or self.worker.src != self.source.text().strip()
                or self.worker.folder != self.review_file.parents[2]
            ):
                raise ValueError("跨会话需重新选择与原摘要相同的本地素材")
            snapshot = self.worker.evidence["media"]
            self.log.appendPlainText("仅复用本次已核验的下载快照，未重新访问链接")
        record, _, raw = reopen(
            self.review_file,
            Path(self.source.text().strip()),
            self.settings,
            hash_media=self.media_digest,
            link_snapshot=snapshot,
        )
        if not raw:
            raise ValueError("无路线许可")
        return record, raw

    def start(self):
        if self.agent and self.agent.state == "running":
            return
        try:
            self.active_review = None
            path = Path(self.route.text())
            if self.settings is not None and (
                path.parent.name == "approved"
                or (self.review_file and path.parent == self.review_file.parent)
            ):
                record, raw = self.validated_route(path)
                self.active_review = (path, record)
                with TemporaryDirectory() as temp:
                    verified = Path(temp) / "grid.json"
                    verified.write_bytes(raw)
                    self.agent = create(verified, self.config)
            else:
                self.agent = create(path, self.config)
            self.folder = self.output()
            journal = attach(self.agent, self.folder)
            self.log.appendPlainText(f"恢复日志 {journal}")
            self.progress.setRange(0, len(self.agent.route.targets))
            self.start_timer()
        except Exception as e:
            if self.agent and self.agent.state == "running":
                self.agent.stop("startup_failed")
            self.log.appendPlainText(str(e))

    def pause(self):
        if self.timer.isActive():
            self.timer.stop()
            self.status.setText("已暂停")

    def resume(self):
        if not self.agent or self.agent.state != "running" or self.timer.isActive():
            return
        if self.active_review:
            try:
                path, record = self.active_review
                if (
                    Path(self.route.text()) != path
                    or self.validated_route(path)[0] != record
                ):
                    raise ValueError("复核记录变化")
            except (OSError, ValueError, KeyError, TypeError) as exc:
                self.agent.stop("review_invalid")
                self.finish()
                self.log.appendPlainText(f"许可复核失败，停止模拟 · {exc}")
                return
        self.start_timer()

    def start_timer(self):
        if self.agent and self.agent.state == "running":
            self.speed.setEnabled(False)
            self.agent.config["interval_ms"] = self.speed.value()
            self.timer.start(self.speed.value())
            self.status.setText("运行中")

    def step(self):
        a = self.agent
        try:
            a.tick()
            if a.image is not None:
                h, w = a.image.shape[:2]
                q = QImage(a.image.data, w, h, a.image.strides[0], QImage.Format_BGR888)
                self.screen.setPixmap(QPixmap.fromImage(q))
            self.progress.setValue(len(a.results))
            self.count = sum(r["result"] == "collected" for r in a.results)
            self.status.setText(f"运行中 · 本次收集 {self.count}")
            self.log.appendPlainText(str(a.actions[-1]["reason"]))
        except Exception as e:
            a.stop("error")
            self.log.appendPlainText(str(e))
        if a.state != "running":
            self.finish()

    def finish(self):
        self.timer.stop()
        self.speed.setEnabled(True)
        self.status.setText(
            f"任务结束 {self.agent.state} · 收集 {sum(r['result'] == 'collected' for r in self.agent.results)}"
        )
        try:
            self.agent.save(self.folder)
            self.log.appendPlainText(f"报告 {self.folder}")
        except Exception as e:
            self.log.appendPlainText(str(e))

    def stop(self):
        if self.worker:
            self.worker.cancel.set()
        if self.agent and self.agent.state == "running":
            self.agent.stop()
            self.finish()

    def closeEvent(self, event):
        self.stop()
        if self.worker and self.worker.isRunning():
            event.ignore()
            QTimer.singleShot(200, self.close)


def launch(route, config, output):
    app = QApplication([])
    from PySide6.QtCore import QSettings

    window = Window(
        route,
        config,
        output,
        QSettings(
            QSettings.IniFormat, QSettings.UserScope, "GameVisionAgent", "offline"
        ),
    )
    window.show()
    return app.exec()


def smoke(folder: Path) -> int:
    """使用包内资源验证 Qt 事件循环，只截取本程序的合成预览。"""

    app = QApplication([])
    window = Window(
        ROOT / "routes/demo.json", ROOT / "config/stress.json", lambda: folder
    )
    window.speed.setValue(10)
    window.show()
    # 用独立临时目录验证打包后的 MJPEG 编解码与路线提取，不保留视频。
    with TemporaryDirectory() as tmp:
        path = sample(Path(tmp) / "中文 示例")
        decoder = Decoder(path, 0.5)
        decoder.start()
        try:
            first = decoder.frames.get(timeout=20)
            if not isinstance(first, tuple) or first[0] != 0.5:
                return 4
        finally:
            decoder.cancel.set()
            if not decoder.wait(5000):
                decoder.wait()
                raise TimeoutError("播放器停止超时")
        if not analyze_job(str(path), Path(tmp) / "analysis", (10, 6), Event())[
            "exported"
        ]:
            return 3
    window.start()

    def check():
        if window.timer.isActive():
            return
        ok = (
            window.agent is not None
            and window.agent.state == "finished"
            and window.progress.value() == 3
            and window.count == 3
            and not window.screen.pixmap().isNull()
            and (folder / "report.json").is_file()
            and window.screen.grab().save(str(folder / "preview.png"))
        )
        app.exit(0 if ok else 1)

    probe = QTimer(window)
    probe.timeout.connect(check)
    probe.start(100)
    QTimer.singleShot(30000, lambda: app.exit(2))
    return app.exec()
