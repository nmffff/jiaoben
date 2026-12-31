"""使用容器原有关键帧索引，按显示时间选择帧，不缓存整段视频。"""

import heapq
import math
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import av
import numpy as np

Cancel = Callable[[], bool]
MAX_PIXELS = 4096 * 2160


@dataclass
class Diagnostics:
    decoded: int = 0
    missing: int = 0
    repeated: int = 0
    backward: int = 0
    indexed: int = 0
    fallback: int = 0
    expected: int = 0
    integrity: str = "unknown"
    scanned_packets: int = 0
    duration_warning: bool = False
    declared_seconds: float | None = None
    observed_seconds: float | None = None

    @property
    def repaired(self) -> int:
        return self.missing + self.repeated + self.backward


def check(cancel: Cancel) -> None:
    if cancel():
        raise InterruptedError("已停止")


def timestamp(
    raw: float | None, previous: float | None, step: float, stats: Diagnostics
) -> float:
    if raw is None or not math.isfinite(raw) or raw < 0:
        stats.missing += 1
    elif previous is None or raw > previous:
        return raw
    elif raw == previous:
        stats.repeated += 1
    else:
        stats.backward += 1
    return 0.0 if previous is None else previous + step


class RetrySequential(Exception):
    pass


def track_duration(stream) -> float | None:
    if stream.duration and stream.duration > 0:
        return float(stream.duration * stream.time_base)
    # Matroska 的轨道 DURATION 是结束时刻。仅用视频轨，不用更长的音频轨。
    try:
        hours, minutes, seconds = stream.metadata.get("DURATION", "").split(":")
        end = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
        value = end - float((stream.start_time or 0) * stream.time_base)
        return value if math.isfinite(value) and value > 0 else None
    except (ValueError, OverflowError):
        return None


def audit_prefix(packets, start: float, stats: Diagnostics, cancel: Cancel) -> float:
    """顺序检查压缩包，不解码像素。小堆允许 B 帧重排，异常一律回退。"""
    pending = []
    previous = None
    key = False
    last_packet = None
    for packet in packets:
        check(cancel)
        if not packet.size:
            break
        stats.scanned_packets += 1
        if packet.pts is None or packet.is_corrupt:
            raise RetrySequential
        pts = float(packet.pts * packet.time_base)
        if (
            last_packet is not None
            and pts <= last_packet
            and not packet.stream.codec_context.has_b_frames
        ):
            raise RetrySequential
        last_packet = pts
        if pts < 0:
            raise RetrySequential
        key |= packet.is_keyframe and pts <= start
        heapq.heappush(pending, pts)
        if len(pending) > 32:
            value = heapq.heappop(pending)
            if previous is not None and value <= previous:
                raise RetrySequential
            previous = value
            if value + 1e-8 >= start and key:
                return value
    while pending:
        value = heapq.heappop(pending)
        if previous is not None and value <= previous:
            raise RetrySequential
        previous = value
        if value + 1e-8 >= start and key:
            return value
    raise RetrySequential


def _frames(
    path: Path, start: float, indexed: bool, stats: Diagnostics, cancel: Cancel
):
    check(cancel)
    with path.open("rb") as source:
        header = source.read(12)
        if header[4:8] == b"ftyp":
            fmt = "mov"
        elif header[8:12] == b"AVI ":
            fmt = "avi"
        elif header.startswith(b"\x1aE\xdf\xa3"):
            fmt = "matroska"
        else:
            raise ValueError("仅支持 MP4、MOV、AVI、MKV 容器")
        source.seek(0)
        with av.open(
            source, format=fmt, options={"protocol_whitelist": "file"}
        ) as container:
            if not container.streams.video:
                raise ValueError("未找到视频轨道")
            stream = container.streams.video[0]
            if stream.width * stream.height > MAX_PIXELS:
                raise ValueError("视频超过单帧像素预算")
            stream.thread_count = 2
            stats.expected = stream.frames
            stats.declared_seconds = track_duration(stream)
            if (
                stats.declared_seconds is None
                and len(container.streams) == 1
                and container.duration
                and container.duration > 0
            ):
                # 多轨文件的总时长可能来自音频，不能据此判断视频截断。
                stats.declared_seconds = container.duration / av.time_base
            rate = stream.average_rate or stream.guessed_rate
            step = 1 / float(rate) if rate and rate > 0 else 1 / 30
            if indexed:
                if not stream.frames and stats.declared_seconds is None:
                    raise RetrySequential
                try:
                    target = audit_prefix(container.demux(stream), start, stats, cancel)
                    container.seek(
                        int(start / stream.time_base), stream=stream, backward=True
                    )
                except (av.FFmpegError, OverflowError) as exc:
                    raise RetrySequential from exc
            previous = first = None
            decoded = sent = 0
            for frame in container.decode(stream):
                check(cancel)
                if frame.is_corrupt:
                    raise ValueError(f"损坏视频帧，已解码 {decoded} 帧")
                if frame.width * frame.height > MAX_PIXELS:
                    raise ValueError("视频超过单帧像素预算")
                tail = (
                    float(frame.duration * frame.time_base) if frame.duration else step
                )
                raw = frame.time if frame.pts is not None else None
                if (
                    indexed
                    and not sent
                    and (
                        raw is None
                        or raw < 0
                        or (previous is None and (raw > start or not frame.key_frame))
                        or (previous is not None and raw <= previous)
                    )
                ):
                    raise RetrySequential
                stamp = timestamp(raw, previous, step, stats)
                previous = stamp
                if first is None:
                    first = stamp
                decoded += 1
                stats.decoded += 1
                if stamp + 1e-8 < start:
                    continue
                if indexed and not sent:
                    if abs(stamp - target) > 1e-8:
                        raise RetrySequential
                    stats.indexed += 1
                    stats.integrity = "partial"
                sent += 1
                yield stamp, frame.to_ndarray(format="bgr24")
                check(cancel)
            if indexed and not sent:
                raise RetrySequential
            if not indexed and stream.frames > decoded:
                raise ValueError(
                    f"解码提前结束，读到 {decoded} 帧，容器报告 {stream.frames} 帧"
                )
            if not sent:
                raise ValueError("指定位置无可读帧")
            # 时长可能包含最后一帧的长停顿，单独记录疑点，不据此宣告截断。
            if not indexed:
                stats.observed_seconds = previous - first + tail
                if stats.expected or stats.declared_seconds is not None:
                    stats.integrity = "consistent"
                if stats.declared_seconds is not None:
                    gap = stats.declared_seconds - stats.observed_seconds
                    stats.duration_warning |= gap > max(0.05, step * 0.75)
                    if gap < -max(0.05, step * 0.75):
                        stats.integrity = "unknown"
                if stats.duration_warning or (
                    stats.expected and stats.expected != decoded
                ):
                    stats.integrity = "suspect"
                elif stats.repaired and not stats.expected:
                    stats.integrity = "unknown"


def replay(
    path: Path,
    start: float = 0,
    speed: float = 0,
    loops: int = 1,
    limit: int | None = None,
    cancel: Cancel = lambda: False,
    diagnostics: Diagnostics | None = None,
) -> Iterator[tuple[float, np.ndarray]]:
    if (
        not math.isfinite(start + speed)
        or start < 0
        or speed < 0
        or loops < 1
        or (limit is not None and limit < 1)
    ):
        raise ValueError("回放参数错误")
    stats = diagnostics or Diagnostics()
    for _ in range(loops):
        indexed = start > 0
        while True:
            frames = _frames(path, start, indexed, stats, cancel)
            sent = 0
            try:
                for stamp, img in frames:
                    if not sent:
                        base, clock = stamp, time.monotonic()
                    if speed:
                        deadline = clock + (stamp - base) / speed
                        while (delay := deadline - time.monotonic()) > 0:
                            check(cancel)
                            time.sleep(min(delay, 0.025))
                    check(cancel)
                    yield stamp, img
                    sent += 1
                    if limit is not None and sent >= limit:
                        break
                break
            except (RetrySequential, av.FFmpegError) as exc:
                if indexed and not sent:
                    indexed = False
                    stats.fallback += 1
                    continue
                raise ValueError(
                    f"视频解码失败，已读 {stats.decoded} 帧，{type(exc).__name__}"
                ) from exc
            finally:
                frames.close()
