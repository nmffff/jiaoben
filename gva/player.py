"""离线无声回放。解码线程有界预读，界面线程按时间戳显示。"""

from multiprocessing import get_context
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event
from time import monotonic

import cv2
import numpy as np
from PySide6.QtCore import Qt, QThread, QTimer
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QGridLayout,
    QLabel,
    QPushButton,
)

from .decoder import Diagnostics, replay
from .display import Preview, follow_screen


def _decode(path: Path, offset: float, buffer, available, sender) -> None:
    stats = Diagnostics()
    try:
        for stamp, frame in replay(path, start=offset, diagnostics=stats):
            h, w = frame.shape[:2]
            scale = min(1, 960 / w, 540 / h)
            if scale < 1:
                frame = cv2.resize(
                    frame, (max(1, round(w * scale)), max(1, round(h * scale)))
                )
            # 一块固定大小的共享像素缓冲。父线程复制后才允许覆盖。
            available.wait()
            available.clear()
            np.frombuffer(buffer, dtype=np.uint8, count=frame.size)[:] = frame.ravel()
            sender.send((stats, (stamp, frame.shape)))
        sender.send((stats, None))
    except (BrokenPipeError, ConnectionResetError):
        # 主窗口关闭时不向已断开的管道重复写入。
        return
    except Exception as exc:
        sender.send((stats, f"回放失败 · {exc}"))
    finally:
        sender.close()


class Decoder(QThread):
    def __init__(self, path: Path, start: float):
        super().__init__()
        self.path = path
        self.offset = start
        self.cancel = Event()
        self.stats = Diagnostics()
        self.frames = Queue(maxsize=3)

    def send(self, item) -> None:
        while not self.cancel.is_set():
            try:
                self.frames.put(item, timeout=0.05)
                return
            except Full:
                continue

    def run(self) -> None:
        ctx = get_context("spawn")
        receiver, sender = ctx.Pipe(duplex=False)
        buffer = ctx.RawArray("B", 960 * 540 * 3)
        available = ctx.Event()
        available.set()
        process = ctx.Process(
            target=_decode, args=(self.path, self.offset, buffer, available, sender)
        )
        try:
            process.start()
            sender.close()
            while not self.cancel.is_set():
                if not receiver.poll(0.025):
                    if not process.is_alive() and not receiver.poll():
                        raise EOFError
                    continue
                self.stats, item = receiver.recv()
                if not isinstance(item, tuple):
                    self.send(item)
                    return
                stamp, shape = item
                frame = (
                    np.frombuffer(buffer, dtype=np.uint8, count=int(np.prod(shape)))
                    .reshape(shape)
                    .copy()
                )
                available.set()
                self.send((stamp, frame))
        except Exception as exc:
            self.send(f"回放进程异常 · {type(exc).__name__}")
        finally:
            sender.close()
            if process.pid is not None:
                process.join(0.05)
                if process.is_alive():
                    process.terminate()
                    process.join(0.5)
                    if process.is_alive():
                        process.kill()
                    process.join()
            process.close()
            receiver.close()


class Player(QDialog):
    def __init__(self, path: Path, parent=None):
        super().__init__(parent)
        self.path = path
        self.setWindowTitle("本地视频回放 · 静音")
        self.resize(850, 560)
        layout = QGridLayout(self)
        self.preview = Preview()
        self.preview.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.preview, 0, 0, 1, 7)
        layout.setRowStretch(0, 1)
        self.status = QLabel()
        self.status.setTextFormat(Qt.PlainText)
        layout.addWidget(self.status, 1, 0, 1, 7)
        self.offset = QDoubleSpinBox()
        self.offset.setRange(0, 86400)
        self.offset.setDecimals(3)
        self.offset.setSuffix(" 秒")
        self.speed = QComboBox()
        self.speed.addItems(["0.25", "0.5", "1", "1.5", "2", "4"])
        self.speed.setCurrentIndex(2)
        self.speed.setToolTip("播放倍速")
        self.loop = QCheckBox("循环")
        self.toggle = QPushButton("暂停")
        step = QPushButton("下一帧")
        seek = QPushButton("跳转")
        stop = QPushButton("停止 Esc")
        for i, widget in enumerate(
            [self.offset, seek, self.speed, self.loop, self.toggle, step, stop]
        ):
            layout.addWidget(widget, 2, i)
        self.toggle.clicked.connect(self.toggle_play)
        step.clicked.connect(self.single)
        seek.clicked.connect(self.restart)
        stop.clicked.connect(self.reject)
        self.speed.currentIndexChanged.connect(self.reset_clock)
        self.timer = QTimer(self)
        self.timer.setInterval(10)
        self.timer.timeout.connect(self.poll)
        self.retry = QTimer(self)
        self.retry.setSingleShot(True)
        self.retry.timeout.connect(self.restart)
        self.worker = None
        self.closing = False
        self.playing = True
        self.restart()

    def showEvent(self, event):
        super().showEvent(event)
        follow_screen(self)

    def restart(self) -> None:
        self.timer.stop()
        if self.closing:
            return
        if self.worker and self.worker.isRunning():
            self.worker.cancel.set()
            if not self.retry.isActive():
                self.retry.start(30)
            return
        self.retry.stop()
        self.worker = Decoder(self.path, self.offset.value())
        self.pending = self.stamp = None
        self.advance = True
        self.status.setText("读取中…")
        self.preview.clear()
        self.worker.start()
        self.timer.start()

    def reset_clock(self):
        self.anchor = self.stamp
        self.clock = monotonic()

    def toggle_play(self):
        self.playing = not self.playing
        self.toggle.setText("暂停" if self.playing else "播放")
        self.reset_clock()
        if self.playing and not self.timer.isActive():
            self.restart()

    def single(self):
        if self.playing:
            self.toggle_play()
        self.advance = True

    def poll(self):
        if not self.playing and not self.advance:
            return
        if self.pending is None:
            try:
                self.pending = self.worker.frames.get_nowait()
            except Empty:
                return
        if self.pending is None or isinstance(self.pending, str):
            self.timer.stop()
            if (
                self.pending is None
                and self.worker.stats.integrity == "unknown"
                and not self.worker.stats.indexed
            ):
                self.pending = "回放结束 · 缺少完整性证据"
            if self.pending is None and self.worker.stats.integrity == "suspect":
                self.pending = "回放提前结束 · 视频时长异常，请检查文件"
            if self.pending is None and self.loop.isChecked():
                self.restart()
            else:
                self.status.setText(self.pending or "回放结束")
                if self.playing:
                    self.toggle_play()
            return
        t, img = self.pending
        if not self.advance and (t - self.anchor) > (monotonic() - self.clock) * float(
            self.speed.currentText()
        ):
            return
        self.stamp = t
        if self.advance:
            self.reset_clock()
        self.advance = False
        self.pending = None
        h, w = img.shape[:2]
        q = QImage(img.data, w, h, img.strides[0], QImage.Format_BGR888)
        self.preview.setPixmap(QPixmap.fromImage(q))
        stats = self.worker.stats
        note = "索引定位" if stats.indexed else "顺序解码"
        self.status.setText(f"{t:.3f} 秒 · {note} · 修正时间戳 {stats.repaired}")

    def done(self, result: int):
        self.closing = True
        self.timer.stop()
        self.worker.cancel.set()
        if self.worker.isRunning():
            QTimer.singleShot(40, lambda: self.done(result))
            return
        super().done(result)


def check_playback(path: Path) -> dict:
    """使用与 GUI 相同的解码线程和子进程，逐帧消费，不持久化画面。"""
    import hashlib
    from dataclasses import asdict
    from queue import Empty

    decoder = Decoder(path, 0)
    running = hashlib.sha256()
    count = 0
    last = -1.0
    decoder.start()
    try:
        while True:
            try:
                item = decoder.frames.get(timeout=30)
            except Empty as exc:
                raise ValueError("回放超时") from exc
            if item is None:
                break
            if not isinstance(item, tuple):
                raise ValueError("回放失败")
            stamp, frame = item
            if not last < stamp or not frame.size:
                raise ValueError("无效帧")
            last = stamp
            count += 1
            running.update(frame.tobytes())
        if (
            not count
            or decoder.stats.repaired
            or decoder.stats.integrity != "consistent"
        ):
            raise ValueError("媒体不完整或时间戳修复")
        return dict(
            frames=count,
            last=last,
            pixels_sha256=running.hexdigest(),
            diagnostics=asdict(decoder.stats),
        )
    finally:
        decoder.cancel.set()
        decoder.wait()
