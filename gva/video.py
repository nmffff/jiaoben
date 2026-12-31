import json
import math
import time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

import cv2

from .core import Route, observe
from .motion import extract, register


class Direct(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def download(url: str, folder: Path, cancel=lambda: False) -> Path:
    """只处理用户确认有权使用的 HTTPS 直链，不解析平台网页。"""
    u = urlsplit(url)
    if u.scheme != "https" or not u.hostname or u.username is not None:
        raise ValueError("仅接受 HTTPS 视频直链")
    path = folder / "input.mp4"
    with build_opener(Direct).open(url, timeout=15) as response, path.open("xb") as out:
        while data := response.read(1024 * 1024):
            if cancel():
                raise InterruptedError
            if out.tell() + len(data) > 512 * 1024**2:
                raise ValueError("视频超过 512 MiB")
            out.write(data)
    return path


def replay(
    path: Path,
    start: float = 0,
    speed: float = 0,
    loops: int = 1,
    limit: int | None = None,
):
    if start < 0 or speed < 0 or loops < 1:
        raise ValueError("回放参数错误")
    with path.open("rb") as f:
        header = f.read(12)
    if (
        header[4:8] != b"ftyp"
        and header[8:12] != b"AVI "
        and not header.startswith(b"\x1aE\xdf\xa3")
    ):
        raise ValueError("仅支持 MP4、MOV、AVI、MKV 容器")
    for _ in range(loops):
        cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
        try:
            fps = cap.get(cv2.CAP_PROP_FPS)
            if not cap.isOpened() or not math.isfinite(fps) or fps <= 0:
                raise ValueError("解码失败")
            first = round(start * fps)
            if first and not cap.set(cv2.CAP_PROP_POS_FRAMES, first):
                raise ValueError("跳转失败")
            clock = time.monotonic()
            n = 0
            while limit is None or n < limit:
                ok, img = cap.read()
                if not ok:
                    if n == 0:
                        raise ValueError("指定位置无可读帧")
                    break
                if speed:
                    time.sleep(max(0, clock + n / fps - time.monotonic()))
                yield (first + n) / fps, img
                n += 1
        finally:
            cap.release()


def analyze(path: Path, folder: Path, size=(10, 6), cancel=lambda: False) -> dict:
    folder.mkdir(exist_ok=True, parents=True)
    prev = key = initial = None
    features = None
    events = []
    targets = []
    trajectory = []
    seen = set()
    segment = 0
    valid = True
    count = 0
    for t, img in replay(path):
        if cancel():
            raise InterruptedError("已停止")
        count += 1
        gray = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (96, 54))

        def change(a, current=gray):
            return float(cv2.absdiff(current, a).mean())

        cut = prev is not None and change(prev) > 45
        segment += int(cut)
        if key is None or cut or change(key) > 2:
            file = f"frame-{count:06}.jpg"
            if len(events) < 500:
                (folder / file).write_bytes(cv2.imencode(".jpg", img)[1].tobytes())
            else:
                file = None
            current = extract(img)
            motion = (
                register(features, current)
                if features is not None and not cut
                else None
            )
            features = current
            events.append(dict(seconds=t, segment=segment, file=file, motion=motion))
            key = gray
        prev = gray
        view = observe(img, size)
        if view is None:
            valid = False
            continue
        if initial is None:
            initial = view
            seen = view.opened.copy()
        if view.walls != initial.walls or not seen <= view.opened:
            valid = False
        if not trajectory or trajectory[-1]["pos"] != view.pos:
            if (
                trajectory
                and sum(
                    abs(x - y)
                    for x, y in zip(trajectory[-1]["pos"], view.pos, strict=True)
                )
                > 1
            ):
                valid = False
            trajectory.append(dict(seconds=t, pos=view.pos, confidence=view.confidence))
        for p in sorted(view.opened - seen):
            if p != view.pos or p not in initial.closed:
                valid = False
            targets.append(p)
        seen.update(view.opened)
    # 不连续或未知画面仅保留分析结果，禁止拼接成可信路线。
    exported = bool(valid and targets and not segment)
    if exported:
        Route(size, initial.pos, initial.walls, targets).export(folder / "route.json")
    report = dict(
        frames=count,
        keyframes=events,
        cuts=segment,
        trajectory=trajectory,
        exported=exported,
    )
    (folder / "analysis.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    return report
