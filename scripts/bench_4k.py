"""Linux 上用已有的四秒原创测试片测量持续读取与单段分析。"""

import resource
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from gva.video import analyze, replay


def benchmark(path: Path) -> None:
    start = perf_counter()
    for n, (_, image) in enumerate(replay(path, loops=90), 1):
        assert image.shape[:2] == (2160, 3840)
        if n % 1800 == 0:
            print(
                n,
                round(perf_counter() - start, 2),
                resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                flush=True,
            )
    with TemporaryDirectory() as tmp:
        report = analyze(path, Path(tmp))
        print(
            report["frames"],
            report["image_bytes"],
            sum(p.stat().st_size for p in Path(tmp).iterdir()),
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        )


if __name__ == "__main__":
    benchmark(Path(sys.argv[1]))
