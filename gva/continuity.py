"""仅相邻静止帧可用的补充证据。禁止将推测的目标再次用作先验。"""

from dataclasses import dataclass
from math import dist

import cv2
import numpy as np

from .view import View
from .vision import Detection, Pose


@dataclass
class Evidence:
    index: int
    ms: int
    view: View
    pose: Pose
    gray: np.ndarray
    direct: list[tuple[str, Detection]]
    text: list[dict]

    def aligned(self, prev: "Evidence") -> bool:
        a, b = self.pose, prev.pose
        return (
            self.index == prev.index + 1
            and 0 < self.ms - prev.ms <= 200
            and self.view == prev.view
            and a.area == b.area
            and dist(a.center, b.center) <= 2
            and abs(a.scale - b.scale) <= 0.02
            and abs((a.angle - b.angle + 180) % 360 - 180) <= 2
        )

    def follows(self, prev: "Evidence") -> bool:
        return (
            self.aligned(prev)
            and min(self.pose.score, prev.pose.score) >= 0.70
            and cv2.absdiff(self.gray, prev.gray).mean() <= 10
        )

    def text_hints(self, prev: "Evidence") -> list[dict]:
        if not self.aligned(prev):
            return []
        hints = []
        for box in prev.text[:3]:
            if not box.get("ocr_suggestion") or box.get("temporal"):
                continue
            x, y, w, h = box["box"]
            delta = cv2.absdiff(self.gray, prev.gray)
            top, bottom = max(0, y - h), y + 2 * h
            delta[top:bottom, :] = 0
            remaining = delta.size - delta[top:bottom, :].size
            if remaining < delta.size * 0.25 or delta.sum() / remaining > 10:
                continue
            a = prev.gray[y : y + h, x : x + w]
            b = self.gray[y : y + h, x : x + w]
            if min(a.std(), b.std()) < 5:
                continue
            if cv2.matchTemplate(a, b, cv2.TM_CCOEFF_NORMED)[0, 0] >= 0.9:
                hints.append(box)
        return hints


def recover(prev: Evidence, now: Evidence) -> list[tuple[str, Detection]]:
    """仅在当前帧保留高纹理的四分之一且其余区域已改变时恢复一次。"""
    if not now.follows(prev):
        return []
    found = []
    for name, d in prev.direct[:32]:
        w, h = d.size
        if (
            d.score < 0.94
            or min(w, h) < 20
            or any(dist(d.center, k.center) < max(w, h) * 0.65 for _, k in now.direct)
        ):
            continue
        x, y = d.center[0] - w // 2, d.center[1] - h // 2
        before = prev.gray[y : y + h, x : x + w]
        current = now.gray[y : y + h, x : x + w]
        best = 0.0
        for old, new in ((before, current), (before.T, current.T)):
            cut = old.shape[1] // 4
            for step in (1, -1):
                a, b = old[:, ::step], new[:, ::step]
                left, right = a[:, :cut], b[:, :cut]
                if (
                    left.size < 128
                    or left.std() < 40
                    or cv2.absdiff(left, right).mean() > 10
                ):
                    continue
                if cv2.absdiff(a[:, cut:], b[:, cut:]).mean() < 35:
                    continue
                score = float(
                    cv2.matchTemplate(left, right, cv2.TM_CCOEFF_NORMED)[0, 0]
                )
                best = max(best, score)
        if best >= 0.97:
            found.append((name, Detection(d.center, d.size, best)))
    return found
