"""同机交替运行单线程及双类别并行搜索，逐项比较标签、中心、尺寸和分数。"""

import json
from time import perf_counter

import cv2
import numpy as np

from gva.vision import classify_icons
from scripts.icon_trials import icons, scenes


def compare(seed: int, n: int):
    templates = icons()
    times = [[], []]
    changed = []
    for i, (name, image, _) in enumerate(scenes(seed, n)):
        if name not in ("near", "overlap", "negative"):
            continue
        outputs = [None, None]
        for k in (i % 2, 1 - i % 2):
            t = perf_counter()
            outputs[k] = classify_icons(image, templates, parallel=bool(k))
            times[k].append(round(1000 * (perf_counter() - t), 2))
        if outputs[0] != outputs[1]:
            changed.append(i)
    return dict(
        seed=seed,
        changed=changed,
        times_ms=times,
        median_ms=np.median(times, axis=1).tolist(),
        p95_ms=np.percentile(times, 95, axis=1).tolist(),
    )


if __name__ == "__main__":
    cv2.setNumThreads(1)
    print(json.dumps([compare(s, 8) for s in (41619, 977133)], indent=2))
