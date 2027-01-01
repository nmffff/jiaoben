"""Linux 原创动态图案单文件，全帧分析，限时限盘。"""

import hashlib
import json
import resource
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import cv2

from gva.video import analyze


def run(root: Path) -> dict:
    if shutil.disk_usage(root).free < 2500 * 1024**2:
        raise OSError("需 2500 MiB 临时空间")
    path = root / "motion.mp4"
    started = time.monotonic()
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=3840x2160:rate=24:duration=300",
            "-vf",
            "noise=alls=6:all_seed=7919:allf=t",
            "-threads",
            "2",
            "-c:v",
            "mpeg4",
            "-b:v",
            "24M",
            "-fs",
            "1700000000",
            str(path),
        ],
        check=True,
        timeout=1500,
    )
    generated = time.monotonic() - started
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    cv2.setNumThreads(1)
    started = time.monotonic()
    report = analyze(
        path, root / "out", cancel=lambda: time.monotonic() - started > 1800
    )
    assert report["frames"] == 7200 and not report["exported"]
    return dict(
        seconds=time.monotonic() - started,
        generation=generated,
        sha256=digest,
        bytes=path.stat().st_size,
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        keys=len(report["keyframes"]),
        **{
            k: report[k]
            for k in (
                "frames",
                "diagnostics",
                "skipped_images",
                "image_bytes",
                "exported",
            )
        },
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(run(Path(tmp))))
