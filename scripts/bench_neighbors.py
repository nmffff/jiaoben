"""交替测试小模板局部复核后端。只在单线程基准进程内临时替换调用。"""

import json
from time import perf_counter
from unittest.mock import patch

import cv2
import numpy as np

from gva import vision
from scripts.icon_trials import icons, scenes


def default_corr(image: np.ndarray, model: np.ndarray) -> np.ndarray:
    return cv2.matchTemplate(image, model, cv2.TM_CCOEFF_NORMED)


def benchmark(seed: int, n: int) -> dict:
    libs = icons()
    backends = default_corr, vision._local_corr
    times = [[], []]
    changed = []
    for i, (group, image, _) in enumerate(scenes(seed, n)):
        if group not in ("near", "overlap"):
            continue
        results = [None, None]
        for k in (i % 2, 1 - i % 2):
            with patch.object(vision, "_local_corr", backends[k]):
                start = perf_counter()
                hits = vision.classify_icons(image, libs)
                times[k].append(round(1000 * (perf_counter() - start), 1))
                results[k] = sorted((name, hit.center) for name, hit in hits)
        if results[0] != results[1]:
            changed.append(i)
    return dict(
        seed=seed,
        per_group=n,
        ipp=cv2.ipp.useIPP(),
        times_ms=times,
        changed=changed,
        median=np.median(times, axis=1).tolist(),
        p95=np.percentile(times, 95, axis=1).tolist(),
    )


if __name__ == "__main__":
    cv2.setNumThreads(1)
    print(json.dumps(benchmark(41619, 6), indent=2))
