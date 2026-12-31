"""Qt 以逻辑像素布局。屏幕改变时只缩小超出工作区的窗口。"""

from PySide6.QtCore import QEvent, QSize, Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLabel, QSizePolicy, QWidget


def fit(window: QWidget) -> None:
    handle = window.windowHandle()
    screen = handle.screen() if handle else None
    if screen is None:
        return
    available = screen.availableGeometry()
    room = available.size() - QSize(24, 56)
    window.resize(window.size().boundedTo(room.expandedTo(QSize(1, 1))))
    frame = window.frameGeometry()
    if not available.contains(frame):
        window.move(
            max(
                available.left(),
                min(frame.left(), available.right() - frame.width() + 1),
            ),
            max(
                available.top(),
                min(frame.top(), available.bottom() - frame.height() + 1),
            ),
        )


def follow_screen(window: QWidget) -> None:
    handle = window.windowHandle()
    if handle and not window.property("followScreen"):
        window.setProperty("followScreen", True)
        handle.screenChanged.connect(
            lambda _: QTimer.singleShot(0, window, lambda: fit(window))
        )
    fit(window)


class Preview(QLabel):
    original: QPixmap | None = None

    def __init__(self, text: str = ""):
        super().__init__(text)
        self.setAlignment(Qt.AlignCenter)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.setMinimumSize(1, 48)

    def setPixmap(self, pixmap: QPixmap) -> None:
        self.original = pixmap
        self.refresh()

    def clear(self) -> None:
        self.original = None
        super().clear()

    def refresh(self) -> None:
        if self.original is None or self.size().isEmpty():
            return
        ratio = self.devicePixelRatioF()
        image = self.original.scaled(
            self.size() * ratio, Qt.KeepAspectRatio, Qt.SmoothTransformation
        )
        image.setDevicePixelRatio(ratio)
        super().setPixmap(image)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refresh()

    def event(self, event):
        result = super().event(event)
        if event.type() == QEvent.DevicePixelRatioChange:
            self.refresh()
        return result
