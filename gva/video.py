import json
import shutil
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

import av
import cv2
import numpy as np

from .core import COLORS, MARK, Route, observe
from .decoder import Diagnostics, check, replay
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
    check(cancel)
    with TemporaryDirectory(dir=folder) as tmp:
        part = Path(tmp) / "input.part"
        with (
            build_opener(Direct).open(url, timeout=4) as response,
            part.open("xb") as out,
        ):
            length = response.headers.get("Content-Length")
            total = int(length) if length is not None else None
            if total is not None and total > 512 * 1024**2:
                raise ValueError("视频超过 512 MiB")
            while True:
                check(cancel)
                data = response.read1(64 * 1024)
                check(cancel)
                if not data:
                    break
                if out.tell() + len(data) > 512 * 1024**2:
                    raise ValueError("视频超过 512 MiB")
                reserve(folder, len(data))
                out.write(data)
            if total is not None and total != out.tell():
                raise ValueError("下载提前结束")
        check(cancel)
        if path.exists():
            raise FileExistsError("下载文件已存在")
        part.rename(path)
    return path


def reserve(folder: Path, amount: int) -> None:
    if shutil.disk_usage(folder).free < amount + 128 * 1024**2:
        raise ValueError("磁盘剩余空间不足，需保留 128 MiB")


def analyze(path: Path, folder: Path, size=(10, 6), cancel=lambda: False) -> dict:
    folder.mkdir(exist_ok=True, parents=True)
    if any(folder.glob("frame-*.jpg")) or any(
        (folder / f).exists() for f in ("analysis.json", "route.json")
    ):
        raise FileExistsError("输出目录已有分析结果，请使用新目录")
    check(cancel)
    with TemporaryDirectory(dir=folder) as tmp:
        staging = Path(tmp)
        result = _analyze(path, staging, size, cancel)
        check(cancel)
        publish(staging, folder)
        return result


def publish(staging: Path, folder: Path) -> None:
    if any(folder.glob("frame-*.jpg")) or any(
        (folder / f).exists() for f in ("analysis.json", "route.json")
    ):
        raise FileExistsError("输出目录已有分析结果，请使用新目录")
    for item in sorted(staging.iterdir(), key=lambda p: p.name == "analysis.json"):
        item.rename(folder / item.name)


MAX_IMAGES = 256 * 1024**2
MAX_RECORDS = 100_000


@lru_cache(maxsize=16)
def _axis(length: int, cells: int, offset: int = 8):
    # 只取与 INTER_AREA 角色采样点相交的源像素，保留边缘面积权重。
    scale = length / (40 * cells)
    start = (np.arange(cells) * 40 + offset) * scale
    index = start.astype(int)[:, None] + np.arange(int(np.ceil(scale)) + 1)
    weight = (
        np.maximum(
            0,
            np.minimum(start[:, None] + scale, index + 1)
            - np.maximum(start[:, None], index),
        )
        / scale
    )
    return index.clip(0, length - 1), weight


def _plausible_grid(image: np.ndarray, size: tuple[int, int]) -> bool:
    h, w = image.shape[:2]
    cols, rows = size
    if (
        image.dtype != np.uint8
        or image.ndim != 3
        or image.shape[2] != 3
        or w < cols * 80
        or h < rows * 80
        or w * h < 1000000
    ):
        return True
    x, wx = _axis(w, cols)
    y, wy = _axis(h, rows)
    colors = image[y[:, None, :, None], x[None, :, None, :]]
    avg = np.einsum("ijabc,ia,jb->ijc", colors, wy, wx)
    # 原观察器半径 60，额外保留 5 级舍入余量。所有可能命中仍走完整观察器。
    if not np.any(np.sum((avg - MARK) ** 2, axis=2) <= 65**2):
        return False
    # 纯色 HUD 也可能接近标记色。检查地形中心，保留原半径 55 加 5 级余量。
    x, wx = _axis(w, cols, 20)
    y, wy = _axis(h, rows, 20)
    colors = image[y[:, None, :, None], x[None, :, None, :]]
    terrain = np.einsum("ijabc,ia,jb->ijc", colors, wy, wx)
    errors = np.sum((terrain[:, :, None, :] - COLORS) ** 2, axis=3)
    return bool(np.all(errors.min(axis=2) <= 60**2))


def _analyze(path, folder, size, cancel):
    stats = Diagnostics()
    stored = 0
    prev = key = initial = None
    features = None
    events = []
    targets = []
    trajectory = []
    seen = set()
    segment = 0
    valid = True
    count = 0
    for t, img in replay(path, cancel=cancel, diagnostics=stats):
        if cancel():
            raise InterruptedError("已停止")
        if len(events) + len(trajectory) >= MAX_RECORDS:
            raise ValueError("分析记录超过预算，请分段处理")
        count += 1
        gray = cv2.cvtColor(cv2.resize(img, (96, 54)), cv2.COLOR_BGR2GRAY)

        def change(a, current=gray):
            return float(cv2.absdiff(current, a).mean())

        cut = prev is not None and change(prev) > 45
        segment += int(cut)
        view = observe(img, size) if _plausible_grid(img, size) else None
        # 目标交互可能只改变少数像素，保留网格反馈帧供复核。
        feedback = bool(view is not None and initial is not None and view.opened - seen)
        if key is None or cut or feedback or change(key) > 2:
            file = f"frame-{count:06}.jpg"
            if len(events) < 500 and stored < MAX_IMAGES:
                encoded = cv2.imencode(".jpg", img)[1]
                if stored + encoded.nbytes <= MAX_IMAGES:
                    reserve(folder, encoded.nbytes)
                    (folder / file).write_bytes(encoded.tobytes())
                    stored += encoded.nbytes
                else:
                    file = None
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
    check(cancel)
    exported = bool(
        stats.integrity == "consistent" and valid and targets and not segment
    )
    if exported:
        Route(size, initial.pos, initial.walls, targets).export(folder / "route.json")
    report = dict(
        frames=count,
        diagnostics=asdict(stats),
        image_bytes=stored,
        skipped_images=sum(e["file"] is None for e in events),
        keyframes=events,
        cuts=segment,
        trajectory=trajectory,
        exported=exported,
    )
    payload = json.dumps(report, ensure_ascii=False).encode()
    reserve(folder, len(payload))
    (folder / "analysis.json").write_bytes(payload)
    return report


def sample(folder: Path) -> Path:
    """仅录制内置合成路线，不读桌面或外部窗口。"""
    from .core import create

    agent = create()
    folder.mkdir(parents=True, exist_ok=False)
    path = folder / "demo.avi"
    w, h = agent.route.size
    # 用 Python 文件对象打开中文路径，避免部分 Windows 编码器丢失字符。
    with path.open("xb") as fp, av.open(fp, "w", format="avi") as writer:
        stream = writer.add_stream("mjpeg", rate=10)
        stream.width, stream.height = w * 40, h * 40
        stream.pix_fmt = "yuvj444p"
        stream.codec_context.qmin = stream.codec_context.qmax = 2
        while agent.state == "running":
            agent.tick()
            for _ in range(2):
                frame = av.VideoFrame.from_ndarray(agent.image, format="bgr24")
                writer.mux(stream.encode(frame))
        writer.mux(stream.encode())
    if sum(1 for _ in replay(path)) != 2 * len(agent.actions):
        raise ValueError("示例视频帧数异常")
    return path
