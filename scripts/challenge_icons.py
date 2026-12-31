"""固定越界压力用例。保留失败记录，不用于重新选择检测阈值。"""

from collections import Counter
from math import dist

import cv2
import numpy as np

from gva.vision import detect
from scripts.evaluate_holdout import symbol


def run() -> dict:
    rng = np.random.default_rng(27551)
    results = {}
    for kind in ("continuous", "covered", "angle", "small", "negative"):
        row = Counter(tp=0, fp=0, fn=0)
        for _ in range(24):
            gray = rng.integers(40, 180, (144, 192), dtype=np.uint8)
            factor = float(
                rng.uniform(0.45, 0.6) if kind == "small" else rng.uniform(0.75, 1.5)
            )
            theta = float(
                rng.uniform(34, 50) if kind == "angle" else rng.uniform(-17, 17)
            )
            patch = cv2.resize(symbol(), None, fx=factor, fy=factor)
            h, w = patch.shape
            patch = cv2.warpAffine(
                patch,
                cv2.getRotationMatrix2D((w / 2, h / 2), theta, 1),
                (w, h),
                borderMode=cv2.BORDER_REPLICATE,
            )
            x, y = int(rng.integers(5, 130)), int(rng.integers(5, 95))
            if kind == "negative":
                cv2.rectangle(gray, (x, y), (x + w, y + h), 220, 2)
            else:
                cut = w // 2 if kind == "covered" else 0
                gray[y : y + h, x + cut : x + w] = patch[:, cut:]
            hits = detect(gray, symbol())
            matched = kind != "negative" and any(
                dist(d.center, (x + w // 2, y + h // 2)) <= 4 for d in hits
            )
            row["tp"] += int(matched)
            row["fp"] += len(hits) - int(matched)
            row["fn"] += int(kind != "negative" and not matched)
        results[kind] = dict(row)
    return results


if __name__ == "__main__":
    cv2.setNumThreads(1)
    print(run())
