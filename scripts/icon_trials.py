"""独立图标压力评估。训练模板不包含背景和测试噪声。"""

import json
import sys
from collections import Counter
from math import dist
from time import perf_counter

import cv2
import numpy as np

from gva.vision import classify_icons
from scripts.evaluate_holdout import symbol


def icons():
    diamond = np.full((24, 32), 30, np.uint8)
    cv2.polylines(
        diamond, [np.int32([[3, 12], [16, 2], [28, 12], [16, 22]])], True, 205, 2
    )
    cv2.circle(diamond, (16, 12), 4, 245, -1)
    return {"box": symbol(), "gem": diamond}


def scenes(seed: int, n: int):
    rng = np.random.default_rng(seed)
    library = icons()
    for group in ("covered", "small", "angle", "near", "overlap", "negative"):
        for i in range(n):
            frame = rng.integers(42, 186, (112, 152), dtype=np.uint8)
            if i % 3 == 1:
                frame = cv2.GaussianBlur(frame, (9, 9), 2)
            if i % 3 == 2:
                frame = np.tile(np.linspace(35, 175, 152, dtype=np.uint8), (112, 1))
                cv2.line(frame, (5, 100), (140, 12), 215, 3)
            labels = []
            prior = 0
            x, y = int(rng.integers(18, 60)), int(rng.integers(15, 60))
            for j in range(2 if group in ("near", "overlap") else 1):
                name = list(library)[(i + j) % 2]
                icon = library[name].copy()
                if group == "negative":
                    icon[:] = 30
                    if i % 4 == 0:
                        cv2.rectangle(icon, (3, 5), (28, 21), 220, 2)
                    elif i % 4 == 1:
                        cv2.circle(icon, (16, 12), 9, 215, 2)
                        cv2.circle(icon, (16, 12), 4, 235, -1)
                    elif i % 4 == 2:
                        cv2.rectangle(icon, (3, 5), (28, 21), 220, 2)
                        cv2.line(icon, (16, 4), (16, 20), 215, 2)
                    else:
                        icon[::4, :] = 175
                k = (
                    rng.uniform(0.45, 0.6)
                    if group == "small"
                    else rng.uniform(0.77, 1.35)
                )
                theta = (
                    rng.uniform(34, 50) * rng.choice([-1, 1])
                    if group == "angle"
                    else rng.uniform(-18, 18)
                )
                patch = cv2.resize(icon, None, fx=k, fy=k)
                h, w = patch.shape
                patch = cv2.warpAffine(
                    patch,
                    cv2.getRotationMatrix2D((w / 2, h / 2), theta, 1),
                    (w, h),
                    borderMode=cv2.BORDER_REPLICATE,
                )
                if j:
                    x += prior + (3 if group == "near" else -int(0.25 * prior))
                prior = w
                roi = frame[y : y + h, x : x + w]
                if group == "covered":
                    part = (
                        np.s_[:, : w // 2],
                        np.s_[:, w // 2 :],
                        np.s_[: h // 2, :],
                        np.s_[h // 2 :, :],
                    )[i % 4]
                    roi[part] = patch[part]
                else:
                    roi[:] = patch
                if group != "negative":
                    labels.append((name, (x + w // 2, y + h // 2)))
            yield (
                group,
                np.clip(
                    frame.astype(float) + rng.normal(0, 5 + i % 5, frame.shape), 0, 255
                ).astype(np.uint8),
                labels,
            )


def run(seed: int, n: int) -> dict:
    templates = icons()
    cases = {}
    confusion = Counter()
    times = []
    errors = []
    for group, img, labels in scenes(seed, n):
        row = cases.setdefault(group, Counter(tp=0, fp=0, fn=0))
        start = perf_counter()
        hits = classify_icons(img, templates)
        times.append((perf_counter() - start) * 1000)
        for name, hit in sorted(hits, key=lambda x: -x[1].score):
            closest = min(labels, key=lambda x: dist(x[1], hit.center), default=None)
            if closest and dist(closest[1], hit.center) <= 4:
                labels.remove(closest)
                confusion[closest[0] + "->" + name] += 1
                if closest[0] == name:
                    errors.append(dist(closest[1], hit.center))
                    row["tp"] += 1
                else:
                    row["fp"] += 1
                    row["fn"] += 1
            else:
                confusion["background->" + name] += 1
                row["fp"] += 1
        for expected, _ in labels:
            confusion[expected + "->miss"] += 1
            row["fn"] += 1
    return dict(
        seed=seed,
        per_group=n,
        cases=cases,
        confusion=confusion,
        median_ms=float(np.median(times)),
        p95_ms=float(np.percentile(times, 95)),
        center_p95=float(np.percentile(errors, 95)) if errors else None,
    )


if __name__ == "__main__":
    cv2.setNumThreads(1)
    print(json.dumps(run(int(sys.argv[1]), int(sys.argv[2])), indent=2))
