"""受审的固定像素区域。只允许等比例缩放，角色锚点需由审核端显式给定。"""

from dataclasses import dataclass
from math import cos, isfinite, radians, sin

import cv2
import numpy as np

from .dataset import require
from .vision import Pose


@dataclass(frozen=True)
class View:
    frame: tuple[int, int]
    roi: tuple[int, int, int, int]
    size: tuple[int, int]
    anchor: tuple[float, float] | None

    @classmethod
    def parse(cls, width: int, height: int, profiles: dict | None) -> "View":
        if profiles is None:
            entry = {
                "roi": [0, 0, width, height],
                "size": [width, height],
                "anchor": None,
            }
        else:
            require(isinstance(profiles, dict), "视图配置")
            entry = profiles.get(f"{width}x{height}")
        require(
            isinstance(entry, dict) and set(entry) == {"roi", "size", "anchor"},
            "缺少受审分辨率或字段错误",
        )
        for key, n in (("roi", 4), ("size", 2)):
            require(
                isinstance(entry[key], list)
                and len(entry[key]) == n
                and all(type(x) is int for x in entry[key]),
                "视图尺寸",
            )
        x, y, w, h = entry["roi"]
        a, b = entry["size"]
        require(
            0 <= x < x + w <= width
            and 0 <= y < y + h <= height
            and 16 <= a <= w
            and 16 <= b <= h
            and a * b <= 307200
            and a * h == b * w,
            "越界或非等比视图",
        )
        point = entry["anchor"]
        if point is not None:
            require(
                isinstance(point, list)
                and len(point) == 2
                and all(type(v) in (int, float) and 0 <= v < 1 for v in point),
                "角色锚点",
            )
        return cls(
            (width, height), (x, y, w, h), (a, b), tuple(point) if point else None
        )

    def crop(self, frame: np.ndarray) -> np.ndarray:
        x, y, w, h = self.roi
        gray = cv2.cvtColor(frame[y : y + h, x : x + w], cv2.COLOR_BGR2GRAY)
        return (
            cv2.resize(gray, self.size, interpolation=cv2.INTER_AREA)
            if self.size != (w, h)
            else gray
        )

    def screen(self, point: tuple) -> list[float]:
        x, y, w, h = self.roi
        return [
            (x + point[0] * w / self.size[0]) / self.frame[0],
            (y + point[1] * h / self.size[1]) / self.frame[1],
        ]

    def reference(self, pose: Pose, shape: tuple) -> list[float] | None:
        u, v = self.anchor or (0.5, 0.5)
        dx, dy = (
            (u - 0.5) * self.size[0] * pose.scale,
            (v - 0.5) * self.size[1] * pose.scale,
        )
        t = radians(pose.angle)
        x = (pose.center[0] + dx * cos(t) + dy * sin(t)) / shape[1]
        y = (pose.center[1] - dx * sin(t) + dy * cos(t)) / shape[0]
        return [x, y] if 0 <= x < 1 and 0 <= y < 1 else None


def calibration(value: object) -> np.ndarray:
    require(
        isinstance(value, list)
        and len(value) == 2
        and all(
            isinstance(row, list)
            and len(row) == 3
            and all(
                type(v) in (int, float) and abs(v) <= 1e8 and isfinite(v) for v in row
            )
            for row in value
        ),
        "平面标定矩阵",
    )
    m = np.asarray(value, dtype=float)
    require(np.linalg.cond(m[:, :2]) < 1e6, "退化标定")
    return m
