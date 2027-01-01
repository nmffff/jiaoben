"""Windows 前台窗口只读采样。未授权场景不调用。"""

import ctypes
import sys
from ctypes import wintypes as wt
from time import monotonic

import cv2
import numpy as np
from PIL import ImageGrab


def region(box: tuple[int, int, int, int], roi: tuple[float, float, float, float]):
    x, y, w, h = box
    left, t, r, b = roi
    if not (0 <= left < r <= 1 and 0 <= t < b <= 1):
        raise ValueError("区域越界")
    result = x + round(left * w), y + round(t * h), x + round(r * w), y + round(b * h)
    if result[0] >= result[2] or result[1] >= result[3]:
        raise ValueError("空区域")
    return result


def client_box(api, hwnd: wt.HWND) -> tuple[int, int, int, int] | None:
    rect = wt.RECT()
    origin = wt.POINT()
    if (
        not api.GetClientRect(hwnd, ctypes.byref(rect))
        or not api.ClientToScreen(hwnd, ctypes.byref(origin))
        or rect.right <= 0
        or rect.bottom <= 0
    ):
        return None
    return origin.x, origin.y, rect.right, rect.bottom


class Monitor:
    def __init__(self, seconds: float = 3, *, expected_pid: int | None = None):
        if expected_pid is not None and not 0 < expected_pid <= 0xFFFFFFFF:
            raise ValueError("窗口进程 ID 无效")
        self.expected_pid = expected_pid
        self.bound_handle = None
        self.last = None
        self.changed = 0.0
        self.seconds = seconds

    def matches(self, api, hwnd: wt.HWND) -> bool:
        if self.expected_pid is None:
            return True
        owner = wt.DWORD()
        if (
            not api.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            or owner.value != self.expected_pid
        ):
            return False
        if self.bound_handle is None:
            self.bound_handle = hwnd.value
        return self.bound_handle == hwnd.value

    def classify(self, img: np.ndarray | None, now: float) -> str:
        if img is None:
            self.last = None
            return "lost"
        thumb = cv2.resize(img, (64, 36), interpolation=cv2.INTER_AREA)
        if self.last is None or cv2.absdiff(thumb, self.last).mean() > 1:
            self.changed = now
            self.last = thumb
        return "frozen" if now - self.changed >= self.seconds else "active"

    def capture(self, title: str, roi=(0.0, 0.0, 1.0, 1.0)):
        if sys.platform != "win32":
            raise OSError("仅 Windows 支持只读捕获")
        if not title.strip():
            raise ValueError("需完整窗口标题")
        api = ctypes.WinDLL("user32", use_last_error=True)
        api.FindWindowW.restype = api.GetForegroundWindow.restype = wt.HWND
        api.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
        dpi = api.SetThreadDpiAwarenessContext
        dpi.restype = wt.HANDLE
        dpi.argtypes = [wt.HANDLE]
        previous = dpi(-4)
        if not previous:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            handle = api.FindWindowW(None, title)
            if not handle:
                return self.classify(None, monotonic()), None
            hwnd = wt.HWND(handle)
            if api.GetForegroundWindow() != handle or api.IsIconic(hwnd):
                self.last = None
                return "unfocused", None
            if not self.matches(api, hwnd):
                self.last = None
                return "identity_changed", None
            before = client_box(api, hwnd)
            if before is None:
                return self.classify(None, monotonic()), None
            bounds = region(before, roi)
            rgb = ImageGrab.grab(bbox=bounds, all_screens=True)
            if (
                api.GetForegroundWindow() != handle
                or api.IsIconic(hwnd)
                or api.FindWindowW(None, title) != handle
            ):
                self.last = None
                return "unfocused", None
            if not self.matches(api, hwnd):
                self.last = None
                return "identity_changed", None
            if client_box(api, hwnd) != before or rgb.size != (
                bounds[2] - bounds[0],
                bounds[3] - bounds[1],
            ):
                self.last = None
                return "geometry_changed", None
            img = cv2.cvtColor(np.asarray(rgb), cv2.COLOR_RGB2BGR)
            return self.classify(img, monotonic()), img
        finally:
            dpi(previous)


def guarded_simulation(
    agent, title: str, cancel, *, monitor: Monitor | None = None, wait=None
) -> None:
    """仅用窗口状态约束内置模拟时钟。窗口像素不进入路线、日志或动作。"""
    from time import sleep

    from .core import World

    if type(agent.port) is not World or not title.strip() or "\x00" in title:
        raise ValueError("仅支持内置模拟和完整窗口标题")
    monitor = monitor or Monitor()
    wait = wait or sleep
    while agent.state == "running":
        if cancel():
            agent.stop("cancelled")
            break
        try:
            state, frame = monitor.capture(title)
            if state == "active" and frame is None:
                state = "lost"
            del frame
        except Exception:
            state = "capture_error"
        if cancel():
            agent.stop("cancelled")
            break
        agent.tick(observation_status=state)
        if agent.state == "running":
            deadline = monotonic() + agent.config["interval_ms"] / 1000
            while (remaining := deadline - monotonic()) > 0 and not cancel():
                wait(min(remaining, 0.05))
