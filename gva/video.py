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
    cancel=lambda: False,
):
    if (
        not math.isfinite(start + speed)
        or start < 0
        or speed < 0
        or loops < 1
        or (limit is not None and limit < 1)
    ):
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
            expected = cap.get(cv2.CAP_PROP_FRAME_COUNT)
            previous = base = clock = None
            decoded = sent = 0
            # 从头按显示时间戳筛选。按平均帧率跳帧会错过变帧率录屏中的停顿。
            while limit is None or sent < limit:
                if cancel():
                    raise InterruptedError("已停止")
                ok, img = cap.read()
                if not ok:
                    if expected > decoded + 0.5:
                        raise ValueError(
                            f"解码提前结束，读到 {decoded} 帧，容器报告 {expected:g} 帧"
                        )
                    if not sent:
                        raise ValueError("指定位置无可读帧")
                    break
                stamp = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
                if (
                    not math.isfinite(stamp)
                    or stamp < 0
                    or (previous is not None and stamp <= previous)
                ):
                    stamp = 0 if previous is None else previous + 1 / fps
                previous = stamp
                decoded += 1
                if stamp + 1e-8 < start:
                    continue
                if base is None:
                    base = stamp
                    clock = time.monotonic()
                if speed:
                    time.sleep(
                        max(0, clock + (stamp - base) / speed - time.monotonic())
                    )
                yield stamp, img
                sent += 1
        finally:
            cap.release()


def analyze(path: Path, folder: Path, size=(10, 6), cancel=lambda: False) -> dict:
    folder.mkdir(exist_ok=True, parents=True)
    if any(folder.glob("frame-*.jpg")) or any(
        (folder / f).exists() for f in ("analysis.json", "route.json")
    ):
        raise FileExistsError("输出目录已有分析结果，请使用新目录")
    prev = key = initial = None
    features = None
    events = []
    targets = []
    trajectory = []
    seen = set()
    segment = 0
    valid = True
    count = 0
    for t, img in replay(path, cancel=cancel):
        if cancel():
            raise InterruptedError("已停止")
        count += 1
        gray = cv2.cvtColor(cv2.resize(img, (96, 54)), cv2.COLOR_BGR2GRAY)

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


def sample(folder: Path) -> Path:
    """仅录制内置合成路线，不读桌面或外部窗口。"""
    from .core import create

    agent = create()
    folder.mkdir(parents=True, exist_ok=False)
    path = folder / "demo.avi"
    w, h = agent.route.size
    writer = cv2.VideoWriter(
        str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (w * 40, h * 40)
    )
    try:
        if not writer.isOpened():
            raise OSError("无法创建 MJPEG 示例")
        while agent.state == "running":
            agent.tick()
            writer.write(agent.image)
            writer.write(agent.image)
    finally:
        writer.release()
    if sum(1 for _ in replay(path)) != 2 * len(agent.actions):
        raise ValueError("示例视频帧数异常")
    return path
