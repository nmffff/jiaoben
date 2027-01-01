"""独立离线预测。只读取白名单任务和经摘要核验的本地资产。"""

import hashlib
import json
import re
from collections import defaultdict
from collections.abc import Callable
from itertools import islice
from pathlib import Path

import cv2
import numpy as np

from .continuity import Evidence, recover
from .dataset import require
from .decoder import Diagnostics
from .review import annotated, regions
from .scoring import _unique
from .view import View, calibration
from .vision import Atlas, classify_icons


def _digest(value: object) -> str:
    require(
        isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None,
        "摘要",
    )
    return value


def _verify(path: Path, digest: str) -> None:
    with path.open("rb") as f:
        require(hashlib.file_digest(f, "sha256").hexdigest() == digest, "资产摘要")


def _image(root: Path, digest: str, limit: int) -> np.ndarray:
    path = root / (digest + ".png")
    require(path.stat().st_size <= limit * 4, "参考文件大小")
    data = path.read_bytes()
    require(
        hashlib.sha256(data).hexdigest() == digest
        and data.startswith(b"\x89PNG\r\n\x1a\n"),
        "参考图摘要或格式",
    )
    w, h = (int.from_bytes(data[i : i + 4], "big") for i in (16, 20))
    require(min(w, h) >= 8 and w * h <= limit, "参考图尺寸")
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
    require(img is not None and img.std() >= 5, "参考图无效")
    return img


def predict(
    root: Path,
    model: Path | None = None,
    *,
    emit: Callable[[dict, dict], None] | None = None,
    _private_snapshot: bool = False,
) -> tuple[list, dict]:
    if _private_snapshot:
        # 副本在降权前已规范化。GetFinalPathNameByHandle 可能要求父目录访问权。
        require(
            root.is_absolute()
            and not getattr(root.lstat(), "st_file_attributes", 0) & 0x400,
            "隔离副本路径",
        )
    else:
        root = root.resolve(strict=True)
    entries = list(islice(root.iterdir(), 271))
    require(len(entries) <= 270, "预测文件过多")
    require(
        all(
            p.is_file()
            and p.stat().st_nlink == 1
            and not p.is_symlink()
            and not getattr(p.lstat(), "st_file_attributes", 0) & 0x400
            and (p.parent == root if _private_snapshot else p.resolve().parent == root)
            for p in entries
        ),
        "预测目录只允许普通文件",
    )
    require(
        (root / "assets.json").stat().st_size <= 65536
        and (root / "tasks.json").stat().st_size <= 1048576,
        "清单大小超限",
    )
    config = (root / "assets.json").read_bytes()
    spec = json.loads(config.decode("utf8"), object_pairs_hook=_unique)
    require(
        isinstance(spec, dict)
        and set(spec) - {"views"} == {"approved", "tasks_sha256", "maps", "templates"}
        and spec["approved"] is True,
        "预测授权",
    )
    if "views" in spec:
        profiles = spec["views"]
        require(isinstance(profiles, dict) and 1 <= len(profiles) <= 32, "视图配置")
        for resolution in profiles:
            require(
                re.fullmatch("[1-9][0-9]{0,4}x[1-9][0-9]{0,4}", resolution) is not None,
                "分辨率格式",
            )
            width, height = map(int, resolution.split("x"))
            View.parse(width, height, profiles)
    raw = (root / "tasks.json").read_bytes()
    require(hashlib.sha256(raw).hexdigest() == spec["tasks_sha256"], "任务摘要")
    tasks = json.loads(raw.decode("utf8"), object_pairs_hook=_unique)
    require(isinstance(tasks, list) and 0 < len(tasks) <= 4096, "任务为空或超过4096条")
    grouped = defaultdict(list)
    seen = set()
    sources = {}
    files = {"assets.json", "tasks.json"}
    for row in tasks:
        require(
            isinstance(row, dict) and set(row) == {"source_id", "media_sha256", "ms"},
            "任务字段",
        )
        digest = _digest(row["media_sha256"])
        source, ms = row["source_id"], row["ms"]
        require(
            isinstance(source, str)
            and source.strip() == source
            and 0 < len(source) <= 128
            and type(ms) is int
            and ms >= 0,
            "任务键",
        )
        require(
            sources.setdefault(digest, source) == source and (digest, ms) not in seen,
            "重复或冲突任务",
        )
        seen.add((digest, ms))
        grouped[digest].append(row)
        files.add(digest + ".video")
    refs, templates = spec["maps"], spec["templates"]
    require(
        isinstance(refs, list)
        and 1 <= len(refs) <= 8
        and isinstance(templates, list)
        and 1 <= len(templates) <= 4,
        "参考数量",
    )
    maps = {}
    transforms = {}
    for item in refs:
        require(
            isinstance(item, dict)
            and set(item) - {"plane"} == {"map", "floor", "sha256"},
            "地图字段",
        )
        key = item["map"], item["floor"]
        require(
            all(isinstance(x, str) and x.strip() and len(x) <= 128 for x in key)
            and key not in maps,
            "地图冲突",
        )
        if "plane" in item:
            transforms[key] = calibration(item["plane"])
        maps[key] = _digest(item["sha256"])
    images = set(maps.values()) | {_digest(x) for x in templates}
    require(len(images) == len(maps) + len(templates), "重复参考")
    files.update(d + ".png" for d in images)
    require(files == {p.name for p in entries}, "目录含额外文件或缺件")
    if model is not None:
        require((model / "chi_sim.traineddata").is_file(), "OCR 模型")
    atlas = Atlas({area: _image(root, d, 4096 * 2160) for area, d in maps.items()})
    icons = {d: _image(root, d, 4096) for d in templates}
    remaining = 24 * 1024**2
    rows, trace = [], []
    for digest, requests in grouped.items():
        path = root / (digest + ".video")
        _verify(path, digest)
        stats = Diagnostics()
        previous = None
        for task, _, frame in annotated(path, requests, stats):
            view = View.parse(frame.shape[1], frame.shape[0], spec.get("views"))
            gray = view.crop(frame)
            match = atlas.search(gray)
            pose = plane = None
            status = "unresolved" if not match else "low_score"
            if match and match.score >= 0.55:
                position = view.reference(match, atlas.references[match.area].shape)
                status = "outside_reference"
                if position is not None:
                    pose = dict(
                        map=match.area[0], floor=match.area[1], position=position
                    )
                    status = "accepted"
                    if view.anchor and match.area in transforms:
                        plane = (transforms[match.area] @ [*position, 1]).tolist()
            direct = classify_icons(gray, icons)
            current = (
                Evidence(stats.decoded, task["ms"], view, match, gray, direct, [])
                if pose
                else None
            )
            prior = (
                previous if current and previous and current.follows(previous) else None
            )
            recovered = recover(prior, current) if prior else []
            hits = direct + recovered
            hints = (
                current.text_hints(previous) if model and current and previous else []
            )
            text = regions(gray, model, hints) if model else []
            if current:
                current.text = text
            previous = current
            chests = [view.screen(hit.center) for _, hit in hits]
            require(len(chests) <= 256, "目标超限")
            row = dict(task, pose=pose, chests=chests)
            detail = dict(
                task,
                pose_score=match.score if match else None,
                status=status,
                frame_size=view.frame,
                roi=view.roi,
                size=view.size,
                anchor=view.anchor,
                plane_xy=plane,
                icon_scores=[hit.score for _, hit in hits],
                temporal_count=len(recovered),
                ocr=text,
            )
            remaining -= len(json.dumps([row, detail], ensure_ascii=False).encode())
            require(remaining >= 0, "诊断记录超过预算")
            if emit is None:
                rows.append(row)
                trace.append(detail)
            else:
                emit(row, detail)
        _verify(path, digest)
    return rows, dict(
        assets_sha256=hashlib.sha256(config).hexdigest(),
        tasks_sha256=spec["tasks_sha256"],
        position_space="reference_image_fraction",
        target_space="frame_fraction",
        frames=trace,
    )
