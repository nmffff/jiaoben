"""Linux 单文件全量分析和 B 帧定位基准。"""

import json
import resource
import sys
from pathlib import Path
from time import perf_counter

import av
import numpy as np

from gva.decoder import Diagnostics, replay
from gva.video import analyze


def run(path: Path, folder: Path) -> None:
    with av.open(str(path)) as media:
        stream = media.streams.video[0]
        assert stream.codec_context.has_b_frames
        target = float(stream.duration * stream.time_base) * 0.93
    stats = Diagnostics()
    stamp, image = next(replay(path, start=target, diagnostics=stats))
    print(path.stat().st_size, stamp, stats, flush=True)
    start = perf_counter()
    report = analyze(path, folder)
    print(
        json.dumps(
            dict(
                seconds=perf_counter() - start,
                peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                bytes=sum(p.stat().st_size for p in folder.iterdir()),
                frames=report["frames"],
                events=len(report["keyframes"]),
                skipped=report["skipped_images"],
                diagnostics=report["diagnostics"],
            )
        ),
        flush=True,
    )
    for t, reference in replay(path):
        if t >= target - 1e-8:
            assert t == stamp and np.array_equal(image, reference)
            print("seek verified")
            return
    raise AssertionError("未找到目标帧")


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
