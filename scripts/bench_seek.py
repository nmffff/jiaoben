"""python -m scripts.bench_seek，生成静音变帧率片段，比较同一解码器的两种读取路径。"""

from fractions import Fraction
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

import av
import numpy as np

from gva.decoder import Diagnostics, replay


def generate(path: Path) -> None:
    with av.open(str(path), "w") as out:
        stream = out.add_stream("mpeg4", rate=10)
        stream.width, stream.height = 320, 180
        stream.pix_fmt = "yuv420p"
        stream.codec_context.time_base = Fraction(1, 1000)
        stream.codec_context.gop_size = 30
        for i in range(6000):
            img = np.full((180, 320, 3), i % 210, np.uint8)
            img[:, i % 300 : i % 300 + 20] = 255
            frame = av.VideoFrame.from_ndarray(img, format="bgr24")
            frame.pts = i * 100 + i // 100 * 250
            frame.time_base = Fraction(1, 1000)
            out.mux(stream.encode(frame))
        out.mux(stream.encode())


def run(path: Path) -> None:
    target = 598.17
    reference = None
    for start in (0, target):
        times = []
        for _ in range(5):
            stats = Diagnostics()
            before = perf_counter()
            for stamp, img in replay(path, start=start, diagnostics=stats):
                if stamp >= target:
                    selected = img
                    break
            else:
                raise RuntimeError("未找到目标")
            times.append((perf_counter() - before) * 1000)
            if reference is None:
                reference = stamp, selected
            assert reference[0] == stamp and np.array_equal(reference[1], selected)
        print(
            f"{start=} {stamp=} {stats.decoded=} {stats.indexed=} median_ms={median(times):.3f}"
        )


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        video = Path(tmp) / "bench.mp4"
        generate(video)
        print("bytes", video.stat().st_size)
        run(video)
