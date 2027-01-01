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


def regions(
    gray: np.ndarray, model: Path | None, prior: list[dict] | None = None
) -> list[dict]:
    if model is None:
        return prompts(gray)
    from .ocr import read_line, stretch

    boxes = prompts(stretch(gray), min_aspect=1.5)
    # 只输出白名单建议，不记录其他识别内容，不改变交互或真值。
    for box in boxes[:3]:
        x, y, w, h = box["box"]
        margin = max(4, h // 3)
        line = gray[max(0, y - margin) : y + h + margin, max(0, x - h) : x + w + h]
        reading = read_line(line, model)
        if not reading.candidate and reading.confidence < 85 and w < 3 * h:
            expanded = gray[
                max(0, y - h // 2) : y + h + h // 2, max(0, x - h) : x + w + h
            ]
            retry = read_line(
                cv2.threshold(stretch(expanded), 0, 255, cv2.THRESH_OTSU)[1], model
            )
            if retry.candidate:
                full = gray[max(0, y - h // 2) : y + h + h // 2, :]
                binary = cv2.threshold(stretch(full), 0, 255, cv2.THRESH_OTSU)[1]
                check = read_line(binary, model)
                if check.candidate and check.text == retry.text:
                    reading = retry
        box["ocr_suggestion"] = reading.text if reading.candidate else ""
        box["ocr_confidence"] = reading.confidence
    if prior:
        for old in prior[:3]:
            word = old.get("ocr_suggestion")
            if (
                not word
                or old.get("temporal")
                or any(b.get("ocr_suggestion") for b in boxes)
            ):
                continue
            x, y, w, h = old["box"]
            # 上一帧只提供区域和核对词，重新识别当前帧并包含整行上下文。
            # 时间复核不得裁掉邻近的否定或消费词。
            line = gray[max(0, y - h // 2) : y + h + h // 2, :]
            reading = read_line(line, model)
            if reading.candidate and reading.text == word:
                boxes.append(
                    dict(
                        box=old["box"],
                        text="",
                        interaction=False,
                        temporal=True,
                        ocr_suggestion=word,
                        ocr_confidence=reading.confidence,
                    )
                )
                break
    return boxes


def review(root: Path, manifest: dict, model: Path | None = None) -> dict:
    counts = validate(root, manifest)
    if model is not None and not (model / "chi_sim.traineddata").is_file():
        raise FileNotFoundError("缺少中文模型")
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
                    regions=regions(gray, model),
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
    root: Path, manifest: dict, split: str, *, include_source: bool = False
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
                if include_source:
                    label = dict(
                        label,
                        source_id=r["source_id"].strip(),
                        media_sha256=r["media_sha256"],
                    )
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
