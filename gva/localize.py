"""独立纹理地图与目标模板的候选位置。分数不是正确概率。"""

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class Candidate:
    center: tuple[int, int]
    score: float
    margin: float

    @property
    def accepted(self) -> bool:
        return self.score >= 0.75 and self.margin >= 0.1


def locate(scene: np.ndarray, patch: np.ndarray) -> Candidate | None:
    if (
        scene.ndim != 2
        or patch.ndim != 2
        or scene.dtype != np.uint8
        or patch.dtype != np.uint8
    ):
        raise ValueError("需单通道八位图")
    h, w = patch.shape
    if min(h, w) < 8 or h > scene.shape[0] or w > scene.shape[1] or patch.std() < 5:
        return None
    scores = cv2.matchTemplate(scene, patch, cv2.TM_CCOEFF_NORMED)
    _, peak, _, (x, y) = cv2.minMaxLoc(scores)
    # 排除当前局部峰的邻域，防止重复纹理产生虚假高置信度。
    scores[
        max(0, y - h // 4) : y + h // 4 + 1, max(0, x - w // 4) : x + w // 4 + 1
    ] = -1
    return Candidate((x + w // 2, y + h // 2), peak, peak - float(scores.max()))


def localize_crop(atlas: np.ndarray, crop: np.ndarray) -> Candidate | None:
    """局部覆盖时用九块独立纹理投票，至少五块同意同一平移。"""
    direct = locate(atlas, crop)
    if direct and direct.accepted:
        return direct
    h, w = crop.shape
    votes = {}
    for i in range(3):
        for j in range(3):
            x, y = j * w // 3, i * h // 3
            tile = crop[y : (i + 1) * h // 3, x : (j + 1) * w // 3]
            candidate = locate(atlas, tile)
            if not candidate or not candidate.accepted:
                continue
            left = candidate.center[0] - tile.shape[1] // 2 - x
            top = candidate.center[1] - tile.shape[0] // 2 - y
            if 0 <= left <= atlas.shape[1] - w and 0 <= top <= atlas.shape[0] - h:
                votes.setdefault((left + w // 2, top + h // 2), []).append(candidate)
    for center, group in votes.items():
        if len(group) >= 5:
            return Candidate(
                center, min(c.score for c in group), min(c.margin for c in group)
            )
    return None
