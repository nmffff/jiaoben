"""原创斜向遮挡、错位内纹与跨楼层拼接压力样本。"""

import json
from math import dist

import cv2
import numpy as np

from gva.vision import Atlas, classify_icons
from scripts.evaluate_holdout import texture
from scripts.icon_trials import icons


def run(seed: int, n: int) -> dict:
    rng = np.random.default_rng(seed)
    library = icons()
    correct = false = wrong = 0
    for i in range(n):
        name = list(library)[i % 2]
        target = library[name]
        h, w = target.shape
        y, x = np.indices((h, w))
        theta = rng.uniform(0, 2 * np.pi)
        mask = (x - w / 2) * np.cos(theta) + (y - h / 2) * np.sin(theta) > 0
        img = rng.integers(40, 190, (90, 125), dtype=np.uint8)
        img[12 : 12 + h, 12 : 12 + w][mask] = target[mask]
        fake = target.copy()
        fake[7:18, 9:23] = np.roll(fake[7:18, 9:23], 6, axis=0)
        img[48 : 48 + h, 68 : 68 + w] = fake
        img = np.clip(img.astype(float) + rng.normal(0, 6, img.shape), 0, 255).astype(
            np.uint8
        )
        found = False
        for label, d in classify_icons(img, library):
            if (
                not found
                and label == name
                and dist(d.center, (12 + w // 2, 12 + h // 2)) <= 4
            ):
                correct += 1
                found = True
            else:
                false += 1
        a, b = texture(rng), texture(rng)
        atlas = Atlas({("demo", "1"): a, ("demo", "2"): b})
        view = a[100:230, 120:280].copy()
        cut = int(rng.integers(65, 95))
        view[:, cut:] = b[100:230, 120 + cut : 280]
        wrong += int(atlas.search(view) is not None)
    return dict(
        seed=seed, n=n, tp=correct, fp=false, fn=n - correct, mixed_floor_accept=wrong
    )


if __name__ == "__main__":
    cv2.setNumThreads(1)
    print(json.dumps(run(178625, 24), indent=2))
