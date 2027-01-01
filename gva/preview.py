"""只读预览仅允许自建的独立 Qt 测试窗口。无桌面截图或外部窗口输入。"""

import ctypes
import multiprocessing as mp
import os
import struct
import sys
import time
from ctypes import wintypes as wt
from queue import Empty

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from .display import Preview

W, H = 320, 180


def visible(api, hwnd: int, pid: int) -> str:
    handle = wt.HWND(hwnd)
    owner = wt.DWORD()
    if (
        not api.GetWindowThreadProcessId(handle, ctypes.byref(owner))
        or owner.value != pid
    ):
        return "身份变化"
    if (
        api.GetForegroundWindow() != hwnd
        or api.IsIconic(handle)
        or not api.IsWindowVisible(handle)
    ):
        return "失焦"
    rect = wt.RECT()
    if (
        not api.GetWindowRect(handle, ctypes.byref(rect))
        or rect.right <= rect.left
        or rect.bottom <= rect.top
    ):
        return "几何未知"
    for _ in range(256):
        above = api.GetWindow(handle, 3)
        if not above:
            return "可见"
        handle = wt.HWND(above)
        if api.IsWindowVisible(handle) and not api.IsIconic(handle):
            other = wt.RECT()
            if (
                not api.GetWindowRect(handle, ctypes.byref(other))
                or other.right <= other.left
                or other.bottom <= other.top
                or (
                    max(rect.left, other.left) < min(rect.right, other.right)
                    and max(rect.top, other.top) < min(rect.bottom, other.bottom)
                )
            ):
                return "可能遮挡"
    return "层级未知"


class Latest:
    """单槽共享内存，子进程卡住或半写时主线程不会等候管道。"""

    def __init__(self, ctx):
        self.lock = ctx.Lock()
        self.buf = ctx.RawArray("B", 128 + W * H * 3)
        self.ready = ctx.RawValue("b", 0)

    def put(self, pid, hwnd, stamp, status, data):
        with self.lock:
            struct.pack_into(
                "<QQd96s?",
                self.buf,
                0,
                pid,
                hwnd,
                stamp,
                status.encode(),
                data is not None,
            )
            if data:
                memoryview(self.buf).cast("B")[128:] = data
            self.ready.value = 1

    def get_nowait(self):
        if not self.lock.acquire(False):
            raise Empty
        try:
            if not self.ready.value:
                raise Empty
            self.ready.value = 0
            pid, hwnd, stamp, status, ok = struct.unpack_from("<QQd96s?", self.buf)
            return (
                pid,
                hwnd,
                stamp,
                status.rstrip(b"\0").decode(),
                bytes(self.buf)[128:] if ok else None,
            )
        finally:
            self.lock.release()


def layout_key(window):
    screen = window.screen()
    if screen is None:
        return None
    return (
        screen.name(),
        screen.geometry().getRect(),
        window.geometry().getRect(),
        window.devicePixelRatioF(),
        screen.logicalDotsPerInch(),
    )


def fixture(name: str, messages, stop) -> None:
    app = QApplication([])
    window = QLabel()
    window.setAlignment(Qt.AlignCenter)
    window.setWindowTitle("自制测试窗口 · " + name)
    window.setFixedSize(W, H)
    window.setStyleSheet(
        "background:#104c58;color:white;font:22px 'Microsoft YaHei UI'"
    )
    window.show()
    identity = int(window.winId())
    pid = os.getpid()
    api = None
    if sys.platform == "win32" and app.platformName() == "windows":
        api = ctypes.WinDLL("user32")
        api.GetWindow.restype = api.GetForegroundWindow.restype = wt.HWND

    layout = layout_key(window)
    invalid = False

    def state():
        nonlocal invalid
        invalid = invalid or layout is None or layout_key(window) != layout
        if invalid:
            return "布局变化"
        if int(window.winId()) != identity:
            return "身份变化"
        return visible(api, identity, pid) if api else "系统不支持"

    def update():
        if stop.is_set() or not mp.parent_process().is_alive():
            app.quit()
            return
        now = time.monotonic()
        window.setText(f"{name}\n{int(now * 10) % 10000:04d}")
        status = state()
        payload = None
        if status == "可见":
            # 只渲染当前控件的内容，其他窗口像素不会进入通道。
            image = (
                window.grab()
                .toImage()
                .scaled(W, H)
                .convertToFormat(QImage.Format_RGB888)
            )
            status = state()
            if status == "可见":
                payload = bytes(image.constBits())
        messages.put(pid, identity, now, status, payload)

    timer = QTimer()
    timer.timeout.connect(update)
    timer.start(125)
    app.exec()


class PreviewDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("授权只读预览")
        layout = QVBoxLayout(self)
        self.choice = QComboBox()
        self.choice.addItems(["自制窗口 A", "自制窗口 B"])
        self.consent = QCheckBox("允许本次只读预览所选自制窗口")
        self.view = Preview()
        self.view.setMinimumSize(W, H)
        self.status = QLabel("仅支持 Windows · 请保持测试窗口在前台")
        self.start = QPushButton("创建并预览")
        self.start.clicked.connect(self.open_fixture)
        stop = QPushButton("停止并清空")
        stop.clicked.connect(self.shutdown)
        for w in (self.choice, self.consent, self.start, self.view, self.status, stop):
            layout.addWidget(w)
        self.process = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.finished.connect(lambda _: self.shutdown())

    def open_fixture(self):
        if not self.consent.isChecked() or self.process:
            self.status.setText("请先确认本次只读许可")
            return
        if QApplication.platformName() != "windows":
            self.status.setText("仅支持 Windows 原生窗口")
            return
        ctx = mp.get_context("spawn")
        self.messages = Latest(ctx)
        self.stop = ctx.Event()
        self.identity = None
        self.deadline = time.monotonic() + 10
        child = ctx.Process(
            target=fixture,
            args=(self.choice.currentText(), self.messages, self.stop),
            daemon=True,
        )
        try:
            child.start()
        except OSError:
            self.messages = None
            self.status.setText("无法启动测试窗口")
            return
        self.process = child
        self.status.setText("正在启动独立测试窗口…")
        for w in (self.choice, self.start, self.consent):
            w.setEnabled(False)
        self.timer.start(80)

    def poll(self):
        if not self.process:
            return
        if not self.process.is_alive():
            self.shutdown(reason="窗口已退出，需重新授权")
            return
        now = time.monotonic()
        if now >= self.deadline:
            self.shutdown(reason="捕获超时")
            return
        try:
            pid, handle, stamp, status, data = self.messages.get_nowait()
        except Empty:
            return
        except (EOFError, OSError):
            self.shutdown(reason="通道中断")
            return
        self.view.clear()
        if status == "布局变化":
            self.shutdown(reason="布局变化，需重新授权")
            return
        if (
            not self.process.is_alive()
            or pid != self.process.pid
            or not handle
            or self.identity not in (None, handle)
            or status == "身份变化"
        ):
            self.shutdown(reason="身份变化，需重新授权")
            return
        if not 0 <= time.monotonic() - stamp < 0.6:
            self.shutdown(reason="捕获超时")
            return
        self.identity = handle
        self.deadline = stamp + 0.6
        self.status.setText(status)
        if status == "可见" and data and len(data) == W * H * 3:
            self.view.setPixmap(
                QPixmap.fromImage(
                    QImage(data, W, H, W * 3, QImage.Format_RGB888).copy()
                )
            )

    def shutdown(self, checked=False, *, reason="已停止"):
        self.timer.stop()
        self.identity = None
        self.view.clear()
        if self.process:
            self.stop.set()
            self.process.join(0.2)
            if self.process.is_alive():
                self.process.kill()
                self.process.join(0.5)
            self.messages = None
            if not self.process.is_alive():
                self.process.close()
            self.process = None
        self.status.setText(reason)
        self.consent.setChecked(False)
        for w in (self.choice, self.start, self.consent):
            w.setEnabled(True)
