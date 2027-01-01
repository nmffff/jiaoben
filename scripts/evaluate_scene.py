"""仅使用独立生成的灰度场景，不读取游戏、用户媒体或网格模拟器。"""

import json

import cv2
import numpy as np

from gva.localize import localize_crop, locate


def evaluate(seed: int = 470, count: int = 40) -> dict:
    rng = np.random.default_rng(seed)
    icon = np.full((16, 20), 32, np.uint8)
    cv2.rectangle(icon, (1, 3), (18, 14), 220, 2)
    cv2.line(icon, (1, 8), (18, 8), 185, 2)
    cv2.circle(icon, (10, 9), 2, 255, -1)
    errors = []
    hits = false = misses = rejected = 0
    scores = []
    for i in range(count):
        atlas = cv2.GaussianBlur(
            rng.integers(0, 256, (256, 384), dtype=np.uint8), (5, 5), 0
        )
        x, y = int(rng.integers(0, 289)), int(rng.integers(0, 193))
        crop = atlas[y : y + 64, x : x + 96].copy()
        u, v = int(rng.integers(0, 77)), int(rng.integers(0, 49))
        present = i % 2 == 0
        if present:
            crop[v : v + 16, u : u + 20] = icon
        crop = np.clip(
            crop.astype(float) + rng.normal(0, 4, crop.shape), 0, 255
        ).astype(np.uint8)
        pose = localize_crop(atlas, crop)
        if pose and pose.accepted:
            errors.append(
                float(np.linalg.norm(np.array(pose.center) - [x + 48, y + 32]))
            )
            scores.append(pose.score)
        else:
            rejected += 1
        box = locate(crop, icon)
        detected = bool(box and box.accepted)
        correct = detected and present and box.center == (u + 10, v + 8)
        hits += int(correct)
        false += int(detected and not correct)
        misses += int(present and not correct)
    return dict(
        seed=seed,
        scenes=count,
        accepted=len(errors),
        rejected=rejected,
        max_error_px=max(errors, default=None),
        min_accepted_score=min(scores, default=None),
        tp=hits,
        fp=false,
        fn=misses,
    )


if __name__ == "__main__":
    print(json.dumps(evaluate()))
