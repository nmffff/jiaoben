"""原创半透明字符覆盖近邻目标，旁置内部纹理错位的相似负例。"""

import json
from math import dist
from time import perf_counter

import cv2
import numpy as np

from gva.vision import classify_icons
from scripts.icon_trials import icons


def run(seed=7124389, n=24):
    rng = np.random.default_rng(seed)
    library = icons()
    times = []
    tp = fp = fn = wrong = 0
    for i in range(n):
        frame = rng.integers(40, 175, (96, 136), dtype=np.uint8)
        truth = []
        for j, x in enumerate((10, 44, 94)):
            name = list(library)[(i + j) % 2]
            icon = library[name].copy()
            if j == 2:
                icon[7:18, 9:23] = np.roll(icon[7:18, 9:23], 6, axis=0)
            else:
                truth.append((name, (x + 16, 46)))
            theta = rng.uniform(-17, 17)
            frame[34:58, x : x + 32] = cv2.warpAffine(
                icon,
                cv2.getRotationMatrix2D((16, 12), theta, 1),
                (32, 24),
                borderMode=cv2.BORDER_REPLICATE,
            )
        layer = frame.copy()
        cv2.putText(
            layer,
            "MAP 07",
            (6, int(rng.integers(43, 57))),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.61,
            245,
            2,
            cv2.LINE_AA,
        )
        alpha = (0.25, 0.45, 0.65)[i % 3]
        image = cv2.addWeighted(frame, 1 - alpha, layer, alpha, 0)
        start = perf_counter()
        hits = classify_icons(image, library)
        times.append((perf_counter() - start) * 1000)
        for name, hit in hits:
            match = next(
                (
                    item
                    for item in truth
                    if item[0] == name and dist(item[1], hit.center) <= 4
                ),
                None,
            )
            if match:
                tp += 1
                truth.remove(match)
            else:
                fp += 1
                wrong += int(dist(hit.center, (110, 46)) <= 4)
        fn += len(truth)
    return dict(
        seed=seed,
        n=n,
        tp=tp,
        fp=fp,
        fn=fn,
        decoy_accept=wrong,
        median_ms=float(np.median(times)),
        p95_ms=float(np.percentile(times, 95)),
    )


if __name__ == "__main__":
    cv2.setNumThreads(1)
    print(json.dumps(run(), indent=2))
