"""仅做离线证据提取，不发送操作。所有坐标为像素。"""

from dataclasses import dataclass
from functools import lru_cache
from math import atan2, degrees, hypot
from typing import Callable, Protocol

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
        # 高分也要检查第二参考，避免相似楼层和跨参考冲突。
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
        if primary is False or second is False:
            return None
        if (
            primary
            and second
            and (
                primary.area != second.area
                or abs((primary.angle - second.angle + 180) % 360 - 180) > 6
                or max(primary.scale, second.scale)
                > 1.1 * min(primary.scale, second.scale)
                or np.linalg.norm(np.subtract(primary.center, second.center)) > 4
            )
        ):
            return None
        return (
            second
            if second and (not primary or second.score > primary.score)
            else primary
        )

    def _match(self, view, points, desc, maps) -> Pose | None | bool:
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
            score = float(mask.mean() * mask.sum() / (mask.sum() + 20))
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
        if not poses:
            return None
        if len(poses) > 1 and poses[0].score - poses[1].score < 0.15:
            return False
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


class Gate(Protocol):
    def accepts(self, score: float) -> bool: ...


@dataclass
class Tracker:
    calibration: Gate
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


@lru_cache(maxsize=32)
def _planes(h: int, w: int) -> tuple[np.ndarray, np.ndarray]:
    y, x = np.indices((h, w))
    masks = []
    for grid, length in ((x, w), (y, h)):
        for cut in (length // 2, round(length * 0.75)):
            masks.extend((grid < cut, grid >= length - cut))
    for i in range(1, 16):
        if i % 4:
            t = i * np.pi / 8
            masks.append(
                (x - (w - 1) / 2) * np.cos(t) + (y - (h - 1) / 2) * np.sin(t) > 0
            )
    weights = np.array(masks, np.float32).reshape(len(masks), -1)
    return weights, weights.sum(axis=1)


def _visible(patch: np.ndarray, reference: np.ndarray) -> float:
    """一次计算各方向的区域矩，要求可见侧相关且遮挡侧不相关。"""
    h, w = patch.shape
    if h * w > 16384:
        return 0.0
    masks, count = _planes(h, w)
    a, b = (img.astype(np.float32).ravel() - 128 for img in (patch, reference))
    terms = np.stack((a, b, a * a, b * b, a * b))
    sums = cv2.gemm(terms, masks, 1, None, 0, flags=cv2.GEMM_2_T)

    def correlation(values, n):
        x, y, xx, yy, xy = values
        var_x = np.maximum(0, xx - x * x / n)
        var_y = np.maximum(0, yy - y * y / n)
        return (xy - x * y / n) / np.sqrt(np.maximum(1, var_x * var_y)), var_y / n

    score, variance = correlation(sums, count)
    other, _ = correlation(terms.sum(axis=1, keepdims=True) - sums, h * w - count)
    valid = (variance >= 144) & (count >= 110) & (other < 0.30)
    valid[8:] &= score[8:] >= 0.91
    return float(np.max(score, where=valid, initial=0))


@lru_cache(maxsize=4)
def _bank(data: bytes, shape: tuple, dtype: np.dtype) -> list:
    icon = np.frombuffer(data, dtype=dtype).reshape(shape)
    bank = []
    for scale in (
        0.42,
        0.45,
        0.48,
        0.51,
        0.54,
        0.57,
        0.60,
        0.65,
        0.7,
        0.75,
        0.8,
        0.85,
        0.9,
        0.95,
        1.0,
        1.05,
        1.1,
        1.15,
        1.2,
        1.25,
        1.3,
        1.35,
        1.4,
        1.45,
        1.5,
    ):
        template = cv2.resize(icon, None, fx=scale, fy=scale)
        h, w = template.shape
        models = []
        for angle in range(-54, 55, 6):
            models.append(
                cv2.warpAffine(
                    template,
                    cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1),
                    (w, h),
                    borderMode=cv2.BORDER_REPLICATE,
                )
            )
        bank.append((scale, models))
    return bank


def detect(
    image: np.ndarray, icon: np.ndarray, threshold: float = 0.84
) -> list[Detection]:
    """全图相关与可见半面复核，弱候选不得仅凭整体分数通过。"""
    if min(icon.shape) < 8 or icon.std() < 5:
        return []
    hits = []
    partial = []
    tiny = []
    key = (icon.tobytes(), icon.shape, icon.dtype)
    # 大模板不进常驻缓存，限制跨帧保留量。
    build = _bank if icon.nbytes <= 4096 else _bank.__wrapped__
    for scale, models in build(*key):
        h, w = models[0].shape
        if h > image.shape[0] or w > image.shape[1]:
            continue
        # 每隔 18 度提出搜索区域，原尺寸复核相邻角度。
        for index in range(0, len(models), 3):
            corr = cv2.matchTemplate(image, models[index], cv2.TM_CCOEFF_NORMED)
            for _ in range(20):
                _, coarse, _, (u, v) = cv2.minMaxLoc(corr)
                if coarse < (0.52 if min(h, w) < 15 else 0.40):
                    break
                corr[
                    max(0, v - h // 2) : v + h // 2 + 1,
                    max(0, u - w // 2) : u + w // 2 + 1,
                ] = -1
                left, top = max(0, u - 3), max(0, v - 3)
                roi = image[top : v + h + 3, left : u + w + 3]
                for j in range(max(0, index - 1), min(len(models), index + 2)):
                    angle = j * 6 - 54
                    rotated = models[j]
                    peak, x, y = coarse, u, v
                    if j != index:
                        _, peak, _, (dx, dy) = cv2.minMaxLoc(
                            cv2.matchTemplate(roi, rotated, cv2.TM_CCOEFF_NORMED)
                        )
                        x, y = left + dx, top + dy
                    if peak < 0.49:
                        continue
                    center = (x + w // 2, y + h // 2)
                    if peak >= threshold:
                        hits.append(Detection(center, (w, h), peak))
                    elif scale <= 0.70 and peak >= 0.65:
                        tiny.append((peak, center, scale, angle))
                    elif min(h, w) >= 15 and abs(angle) <= 24:
                        partial.append((peak, x, y, rotated))
    # 小目标在同一个取整尺寸内仍有多个采样相位。只对局部候选加密，不改变接受阈值。
    for _, (cx, cy), base, angle in sorted(tiny, reverse=True)[:32]:
        if any(
            hypot(cx - k.center[0], cy - k.center[1]) < 0.5 * min(k.size) for k in hits
        ):
            continue
        for delta in (-0.02, -0.01, 0, 0.01, 0.02):
            test = cv2.resize(icon, None, fx=base + delta, fy=base + delta)
            h, w = test.shape
            x = max(0, cx - w // 2 - 2)
            y = max(0, cy - h // 2 - 2)
            sub = image[y : y + h + 4, x : x + w + 4]
            if sub.shape[0] < h or sub.shape[1] < w:
                continue
            for turn in (angle - 2, angle, angle + 2):
                model = cv2.warpAffine(
                    test,
                    cv2.getRotationMatrix2D((w / 2, h / 2), turn, 1),
                    (w, h),
                    borderMode=cv2.BORDER_REPLICATE,
                )
                _, score, _, (dx, dy) = cv2.minMaxLoc(
                    cv2.matchTemplate(sub, model, cv2.TM_CCOEFF_NORMED)
                )
                if score >= threshold:
                    hits.append(
                        Detection((x + dx + w // 2, y + dy + h // 2), (w, h), score)
                    )
    # 先处理强命中。只在尚无可靠解释的位置复核可见区域。
    for peak, x, y, rotated in sorted(partial, key=lambda p: -p[0])[:256]:
        h, w = rotated.shape
        center = (x + w // 2, y + h // 2)
        if any(
            hypot(center[0] - k.center[0], center[1] - k.center[1]) < 0.5 * min(k.size)
            for k in hits
        ):
            continue
        visible = _visible(image[y : y + h, x : x + w], rotated)
        score = 0.9 * visible + 0.1 * peak
        if visible >= 0.89 and score >= threshold:
            hits.append(Detection(center, (w, h), score))
    kept = []
    for item in sorted(hits, key=lambda a: -a.score):
        if all(
            hypot(item.center[0] - k.center[0], item.center[1] - k.center[1])
            > max(min(item.size), min(k.size)) * 0.62
            for k in kept
        ):
            kept.append(item)
    return kept


def classify_icons(
    image: np.ndarray, templates: dict[str, np.ndarray]
) -> list[tuple[str, Detection]]:
    """若两个类别在同一位置给出接近的响应，则拒绝该目标。"""
    hits = [
        (name, hit) for name, icon in templates.items() for hit in detect(image, icon)
    ]
    return [
        (name, hit)
        for name, hit in hits
        if not any(
            other != name
            and np.linalg.norm(np.subtract(hit.center, k.center))
            < 0.5 * min(*hit.size, *k.size)
            and k.score >= hit.score - 0.06
            for other, k in hits
        )
    ]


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
