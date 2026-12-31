"""离线观测状态机。回退只标记需复核的历史帧，不执行移动。"""

import json
import math
from dataclasses import asdict
from pathlib import Path

import cv2
import numpy as np

from .vision import Pose, Tracker


class Recovery:
    def __init__(self, tracker: Tracker, folder: Path, save_frames: bool = False):
        folder.mkdir(parents=True, exist_ok=False)
        self.tracker = tracker
        self.folder = folder
        self.save_frames = save_frames
        self.checkpoint = None
        self.stopped = False
        self.previous = -1
        self.saved = 0

    def observe(
        self,
        ms: int,
        pose: Pose | None,
        state: str = "active",
        image: np.ndarray | None = None,
    ) -> tuple[str, Pose | None]:
        if self.stopped:
            return "stopped", None
        if type(ms) is not int or ms < 0 or ms <= self.previous:
            state = "invalid_time"
        self.previous = ms
        if pose and (
            not all(
                math.isfinite(v)
                for v in (*pose.center, pose.angle, pose.scale, pose.score)
            )
            or pose.scale <= 0
        ):
            state = "invalid_pose"
        if state in ("lost", "occluded", "loading"):
            action, current = self.tracker.update(None)
        elif state == "active":
            action, current = self.tracker.update(pose)
        else:
            # 未知状态、失焦、取消、战斗等都不得沿用上一个定位。
            action, current = "stopped", None
        self.stopped = action == "stopped"
        if current:
            self.checkpoint = ms
        entry = dict(
            ms=ms,
            state=state,
            action=action,
            confirmed=asdict(current) if current else None,
            review_ms=self.checkpoint if not current else None,
            attempts=self.tracker.lost,
        )
        try:
            if (
                not current
                and self.save_frames
                and image is not None
                and self.saved < 8
            ):
                h, w = image.shape[:2]
                ratio = min(1.0, 640 / w, 360 / h)
                preview = cv2.resize(
                    image, (max(1, round(w * ratio)), max(1, round(h * ratio)))
                )
                ok, data = cv2.imencode(".jpg", preview)
                if not ok:
                    raise OSError("证据编码失败")
                name = f"evidence-{self.saved}.jpg"
                (self.folder / name).write_bytes(data.tobytes())
                self.saved += 1
                entry["evidence"] = name
            with (self.folder / "events.jsonl").open("a", encoding="utf8") as out:
                out.write(json.dumps(entry, ensure_ascii=False, allow_nan=False) + "\n")
        except Exception:
            self.stopped = True
            raise
        return action, current


class GridGate:
    """网格观察器的色差阈值，不使用合成地图的概率校准。"""

    def accepts(self, score: float) -> bool:
        return 0.75 <= score <= 1


def attach(agent, folder: Path) -> Path:
    from tempfile import mkdtemp

    folder.mkdir(parents=True, exist_ok=True)
    run = Path(mkdtemp(prefix="recovery-", dir=folder))
    guard = Recovery(Tracker(GridGate()), run / "journal", save_frames=True)

    def observe(ms, view, frame):
        pose = None
        state = "lost"
        if view is not None:
            state = "active" if view.walls == agent.route.walls else "map_changed"
            pose = Pose(("grid", "0"), view.pos, 0, 1, view.confidence)
        return guard.observe(ms, pose, state, frame)[0]

    agent.guard = observe
    return guard.folder
