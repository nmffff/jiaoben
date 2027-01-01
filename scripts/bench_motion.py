"""Linux 原创动态图案单文件，全帧分析，限时限盘。"""

import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import cv2

from gva.video import analyze


def run(root: Path, seconds=300, reserve_mib=900, check_only=False) -> dict:
    if seconds < 1 or reserve_mib < 900:
        raise ValueError("时长须为正，预留至少 900 MiB")
    # 24 Mbit/s，保留原五分钟编码余量，另留分析及文件系统空间。
    cap = (seconds * 1_700_000_000 + 299) // 300
    required = cap + reserve_mib * 1024**2
    free = shutil.disk_usage(root).free
    budget = dict(
        media_cap=cap, required_bytes=required, free_bytes=free, fits=free >= required
    )
    if check_only:
        return budget
    if free < required:
        raise OSError(f"临时空间不足，需 {required} 字节，可用 {free} 字节")
    import resource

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
            f"testsrc2=size=3840x2160:rate=24:duration={seconds}",
            "-vf",
            "noise=alls=6:all_seed=7919:allf=t",
            "-threads",
            "2",
            "-c:v",
            "mpeg4",
            "-b:v",
            "24M",
            "-fs",
            str(cap),
            str(path),
        ],
        check=True,
        timeout=max(1500, seconds * 5),
    )
    generated = time.monotonic() - started
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    cv2.setNumThreads(1)
    started = time.monotonic()
    report = analyze(
        path,
        root / "out",
        cancel=lambda: time.monotonic() - started > max(1800, seconds * 6),
    )
    if report["frames"] != seconds * 24 or report["exported"]:
        raise RuntimeError("帧数不足或意外导出，基准无效")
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=300)
    parser.add_argument("--reserve-mib", type=int, default=900)
    parser.add_argument("--work-dir", type=Path)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args(argv)
    if args.seconds < 1 or args.reserve_mib < 900:
        parser.error("时长须为正，预留至少 900 MiB")
    with tempfile.TemporaryDirectory(dir=args.work_dir) as tmp:
        result = run(Path(tmp), args.seconds, args.reserve_mib, args.check_only)
        print(json.dumps(result))
        return 0 if result.get("fits", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
