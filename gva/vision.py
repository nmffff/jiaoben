"""仅做离线证据提取，不发送操作。所有坐标为像素。"""

from dataclasses import dataclass
from math import atan2, degrees, hypot
from typing import Callable

import cv2
import numpy as np

Area = tuple[str, str]


@dataclass(frozen=True)
class Pose:
    area: Area
    center: tuple[float, float]
    angle: float
    scale: float
    score: float


class Atlas:
    def __init__(self, maps: dict[Area, np.ndarray]):
        self.sift = cv2.SIFT_create(nfeatures=1200, contrastThreshold=0.02)
        self.references = maps.copy()
        self.soft = None
        self.maps = {
            key: (image.shape, self.sift.detectAndCompute(image, None))
            for key, image in maps.items()
        }

    def search(self, view: np.ndarray) -> Pose | None:
        points, desc = self.sift.detectAndCompute(view, None)
        if desc is None:
            return None
        primary = self._match(view, points, desc, self.maps)
        if primary and primary.score >= 0.8:
            return primary
        # 只有首轮证据不足才构建平滑参考。两个参考对楼层或位置意见不一时拒识。
        if self.soft is None:
            self.soft = {
                key: (
                    image.shape,
                    self.sift.detectAndCompute(
                        cv2.GaussianBlur(image, (7, 7), 1.4), None
                    ),
                )
                for key, image in self.references.items()
            }
        second = self._match(view, points, desc, self.soft)
        if (
            primary
            and second
            and (
                primary.area != second.area
                or np.linalg.norm(np.subtract(primary.center, second.center)) > 4
            )
        ):
            return None
        return (
            second
            if second and (not primary or second.score > primary.score)
            else primary
        )

    def _match(self, view, points, desc, maps) -> Pose | None:
        h, w = view.shape[:2]
        poses = []
        for area, (shape, (features, reference)) in maps.items():
            if reference is None or len(reference) < 2:
                continue
            pairs = cv2.BFMatcher().knnMatch(desc, reference, k=2)
            good = [a for a, b in pairs if a.distance < 0.72 * b.distance]
            if len(good) < 8:
                continue
            src = np.float32([points[m.queryIdx].pt for m in good])
            dst = np.float32([features[m.trainIdx].pt for m in good])
            matrix, mask = cv2.estimateAffinePartial2D(
                src, dst, method=cv2.RANSAC, ransacReprojThreshold=2
            )
            if matrix is None or mask.sum() < 8 or mask.mean() < 0.5:
                continue
            support = src[mask.ravel() != 0]
            if np.any(np.ptp(support, axis=0) < np.array([w, h]) * 0.25):
                continue
            x, y = matrix @ np.array([w / 2, h / 2, 1])
            scale = hypot(*matrix[0, :2])
            if not (0.45 <= scale <= 2.2 and 0 <= x < shape[1] and 0 <= y < shape[0]):
                continue
            score = float(mask.mean() * min(1, mask.sum() / 35))
            poses.append(
                Pose(
                    area,
                    (float(x), float(y)),
                    degrees(atan2(matrix[0, 1], matrix[0, 0])),
                    scale,
                    score,
                )
            )
        poses.sort(key=lambda p: p.score, reverse=True)
        if not poses or (len(poses) > 1 and poses[0].score - poses[1].score < 0.15):
            return None
        return poses[0]


@dataclass(frozen=True)
class Calibration:
    """分箱加一平滑，合并不满足单调性的相邻块。无样本区间拒绝外推。"""

    rates: tuple[float, ...]
    counts: tuple[int, ...]

    @classmethod
    def fit(cls, rows: list[tuple[float, bool]], bins: int = 5):
        n = [0] * bins
        hits = [0] * bins
        for score, ok in rows:
            if not 0 <= score <= 1:
                raise ValueError("分数越界")
            i = min(bins - 1, int(score * bins))
            n[i] += 1
            hits[i] += int(ok)
        blocks = []
        for i, total in enumerate(n):
            if not total:
                continue
            blocks.append(([i], hits[i] + 1, total + 2))
            while (
                len(blocks) > 1
                and blocks[-2][1] * blocks[-1][2] > blocks[-1][1] * blocks[-2][2]
            ):
                right, b, m = blocks.pop()
                left, a, k = blocks.pop()
                blocks.append((left + right, a + b, k + m))
        rates = [0.0] * bins
        for ids, a, k in blocks:
            for i in ids:
                rates[i] = a / k
        return cls(tuple(rates), tuple(n))

    def probability(self, score: float) -> float:
        if not 0 <= score <= 1:
            return 0.0
        i = min(len(self.rates) - 1, int(score * len(self.rates)))
        return self.rates[i]

    def accepts(self, score: float) -> bool:
        if not 0 <= score <= 1:
            return False
        i = min(len(self.rates) - 1, int(score * len(self.rates)))
        return self.counts[i] >= 5 and self.probability(score) >= 0.8


@dataclass
class Tracker:
    calibration: Calibration
    last: Pose | None = None
    lost: int = 0
    pending: Pose | None = None

    def update(self, pose: Pose | None) -> tuple[str, Pose | None]:
        if self.lost >= 4:
            return "stopped", None
        if pose is None or not self.calibration.accepts(pose.score):
            self.pending = None
            self.lost += 1
            return ("stopped" if self.lost >= 4 else "relocalize"), None
        if self.last and (
            self.lost
            or self.last.area != pose.area
            or np.linalg.norm(np.subtract(self.last.center, pose.center)) > 40
        ):
            if (
                not self.pending
                or self.pending.area != pose.area
                or np.linalg.norm(np.subtract(self.pending.center, pose.center)) > 6
            ):
                self.pending = pose
                self.lost += 1
                return ("stopped" if self.lost >= 4 else "confirm"), None
        self.last = pose
        self.lost = 0
        self.pending = None
        return "located", pose


@dataclass(frozen=True)
class Detection:
    center: tuple[int, int]
    size: tuple[int, int]
    score: float


def detect(
    image: np.ndarray, icon: np.ndarray, threshold: float = 0.72
) -> list[Detection]:
    """多尺度相关匹配，以中心距离合并相邻响应。"""
    hits = []
    for scale in (0.75, 0.8, 0.9, 1.0, 1.1, 1.2, 1.25, 1.3, 1.4, 1.5):
        template = cv2.resize(icon, None, fx=scale, fy=scale)
        h, w = template.shape
        if h > image.shape[0] or w > image.shape[1] or template.std() < 5:
            continue
        for angle in (-15, -7.5, 0, 7.5, 15):
            rotated = cv2.warpAffine(
                template,
                cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1),
                (w, h),
                borderMode=cv2.BORDER_REPLICATE,
            )
            corr = cv2.matchTemplate(image, rotated, cv2.TM_CCOEFF_NORMED)
            for _ in range(20):
                _, peak, _, (x, y) = cv2.minMaxLoc(corr)
                if peak < threshold:
                    break
                hits.append(Detection((x + w // 2, y + h // 2), (w, h), peak))
                corr[
                    max(0, y - h // 2) : y + h // 2 + 1,
                    max(0, x - w // 2) : x + w // 2 + 1,
                ] = -1
    kept = []
    for item in sorted(hits, key=lambda a: -a.score):
        if all(
            hypot(item.center[0] - k.center[0], item.center[1] - k.center[1])
            > min(*item.size, *k.size) * 0.65
            for k in kept
        ):
            kept.append(item)
    return kept


def prompts(
    gray: np.ndarray, ocr: Callable[[np.ndarray], str] | None = None
) -> list[dict]:
    """仅给出文字区域和可选本地 OCR 候选，不能充当交互成功反馈。"""
    edges = cv2.morphologyEx(gray, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
    merged = cv2.morphologyEx(
        (edges > 60).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 9), np.uint8)
    )
    boxes = cv2.findContours(merged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
    results = []
    for contour in sorted(boxes, key=cv2.contourArea, reverse=True):
        x, y, w, h = cv2.boundingRect(contour)
        if 8 <= h <= 80 and w >= 2 * h:
            text = ocr(gray[y : y + h, x : x + w]) if ocr else ""
            results.append(
                dict(
                    box=[x, y, w, h],
                    text=text,
                    interaction=text.strip() in {"打开", "调查", "交互"},
                )
            )
            if len(results) >= 16:
                break
    return results
