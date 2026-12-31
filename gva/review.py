"""已授权资料的本地逐帧复核。仅输出统计和真值索引，不复制媒体。"""

import json
from collections.abc import Iterator
from pathlib import Path

import cv2
import numpy as np

from .dataset import require, validate
from .decoder import Diagnostics, replay
from .vision import prompts


def annotated(
    path: Path, labels: list[dict], stats: Diagnostics
) -> Iterator[tuple[dict, float, np.ndarray]]:
    # 毫秒四舍五入后的时间戳必须唯一对应一帧，禁止把停顿中的标注挪到下一帧。
    remaining = {entry["ms"]: entry for entry in labels}
    matched = set()
    for t, image in replay(path, diagnostics=stats):
        ms = round(t * 1000)
        require(ms not in matched, "同毫秒多帧")
        if ms in remaining:
            matched.add(ms)
            yield remaining.pop(ms), t, image
    require(not remaining, "真值未对齐")
    require(
        stats.integrity == "consistent" and not stats.repaired, "媒体完整性或时钟异常"
    )


def review(root: Path, manifest: dict) -> dict:
    counts = validate(root, manifest)
    sources = []
    for i, r in enumerate(manifest["sources"]):
        stats = Diagnostics()
        frames = []
        last = None
        for label, t, img in annotated(root / r["media"], r["frames"], stats):
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            thumb = cv2.resize(gray, (32, 18), interpolation=cv2.INTER_AREA)
            flags = []
            if gray.std() < 8:
                flags.append("low_contrast")
            if cv2.Laplacian(gray, cv2.CV_32F).var() < 15:
                flags.append("low_edge_energy")
            if last is not None and cv2.absdiff(last, thumb).mean() < 2:
                flags.append("near_duplicate")
            last = thumb
            frames.append(
                dict(
                    ms=label["ms"],
                    seconds=t,
                    flags=flags,
                    regions=prompts(gray),
                    targets=len(label["chests"]),
                )
            )
        sources.append(
            dict(
                index=i,
                split=r["split"],
                area=[r["map"], r["floor"]],
                frames=frames,
                decoded=stats.decoded,
            )
        )
    return dict(
        counts=counts,
        sources=sources,
        needs_review=any(f["flags"] for s in sources for f in s["frames"]),
    )


def import_split(
    root: Path, manifest: dict, split: str
) -> Iterator[tuple[tuple[str, str], dict, np.ndarray]]:
    """先完整复核再按用途读入。固定已审查的本地文件，不允许在读取时改动。"""
    require(split in ("train", "holdout"), "分组")
    report = review(root, manifest)
    require(not report["needs_review"], "待复核质量问题")
    validate(root, manifest)
    for r in manifest["sources"]:
        if r["split"] == split:
            for label, _, img in annotated(
                root / r["media"], r["frames"], Diagnostics()
            ):
                yield (r["map"], r["floor"]), label, img


if __name__ == "__main__":
    import sys

    path = Path(sys.argv[1])
    print(
        json.dumps(
            review(path.parent, json.loads(path.read_text(encoding="utf8"))),
            ensure_ascii=False,
        )
    )
