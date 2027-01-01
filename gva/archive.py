"""离线复核的本机摘要登记。记录不携带任何自动打开的媒体路径。"""

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path

from .dataset import require
from .jobs import digest
from .scoring import _unique


def plain(path: Path) -> None:
    info = path.lstat()
    require(
        path.is_file()
        and info.st_nlink == 1
        and not path.is_symlink()
        and not getattr(info, "st_file_attributes", 0) & 0x400,
        "非独立普通文件",
    )


def checked(folder: Path, name: str, expected: str) -> bytes:
    require(
        Path(name).name == name and ":" not in name and "\\" not in name, "引用名无效"
    )
    path = folder / name
    plain(path)
    require(path.stat().st_size <= 32 * 1024**2, "文件超限")
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == expected, "文件在分析后发生变化")
    return raw


def stamp(record: dict, kind: str) -> bytes:
    require(kind in ("local", "authorized_link"), "来源类型")
    return json.dumps(
        dict(
            record,
            schema=2,
            source_kind=kind,
            approved_utc=datetime.now(UTC).isoformat(),
            scope="offline_grid" if record["route_sha256"] else "reference_only",
        ),
        indent=2,
        allow_nan=False,
    ).encode()


def _key(raw: bytes) -> str:
    record = json.loads(raw, object_pairs_hook=_unique)
    require(
        isinstance(record, dict)
        and isinstance(record.get("source_sha256"), str)
        and re.fullmatch("[a-f0-9]{64}", record["source_sha256"]),
        "未登记的来源",
    )
    return "reviews/" + record["source_sha256"] + "/" + hashlib.sha256(raw).hexdigest()


def pin(settings, raw: bytes) -> str:
    key = _key(raw)
    if settings is not None:
        settings.setValue(key, "active")
        settings.sync()
        require(not settings.status().value, "本机审批登记失败")
    return key


def read_record(file: Path, settings) -> tuple[str, dict]:
    require(
        settings is not None and file.name == "review.json", "需本机登记的 review.json"
    )
    plain(file)
    require(file.stat().st_size <= 8192, "复核记录超限")
    raw = file.read_bytes()
    key = _key(raw)
    settings.sync()
    require(
        not settings.status().value and settings.value(key) == "active",
        "未登记、已撤销或记录发生变化",
    )
    record = json.loads(raw, object_pairs_hook=_unique)
    require(
        record["schema"] == 2
        and record["simulation_only"] is True
        and record["map_calibrated"] is False
        and record["scope"]
        == ("offline_grid" if record["route_sha256"] else "reference_only"),
        "复核范围",
    )
    return key, record


def revoke(file: Path, settings) -> None:
    key, _ = read_record(file, settings)
    settings.remove(key.rsplit("/", 1)[0])
    settings.sync()
    require(not settings.status().value, "撤销登记失败")


def reopen(
    file: Path,
    media: Path,
    settings,
    *,
    hash_media=digest,
    link_snapshot: str | None = None,
) -> tuple[dict, bytes, bytes | None]:
    _, r = read_record(file, settings)
    folder = file.parent
    analysis = folder.parent.parent
    require(
        folder.name == "approved"
        and folder.parent.name.startswith("review-")
        and all(
            not p.is_symlink() and not p.is_junction()
            for p in (folder, folder.parent, analysis)
        ),
        "复核目录结构",
    )
    if link_snapshot is not None:
        require(
            r["source_kind"] == "authorized_link"
            and link_snapshot == r["source_sha256"],
            "链接分析快照变化",
        )
    else:
        plain(media)
        require(hash_media(media) == r["source_sha256"], "来源发生变化")
    require(read_record(file, settings)[1] == r, "复核许可已变化")
    report = json.loads(
        checked(analysis, "analysis.json", r["analysis_sha256"]),
        object_pairs_hook=_unique,
    )
    name = r["reference_png_sha256"]
    require(re.fullmatch("[a-f0-9]{64}", name), "参考图摘要")
    image = checked(folder, name + ".png", name)
    checked(folder, "reference.jpg", r["reference_sha256"])
    candidates = [
        f
        for f in report["keyframes"]
        if f["seconds"] == r["seconds"] and f["segment"] == r["segment"]
    ]
    require(
        len(candidates) == 1
        and re.fullmatch(r"frame-[0-9]+\.jpg", candidates[0]["file"] or ""),
        "关键帧引用",
    )
    checked(analysis, candidates[0]["file"], r["reference_sha256"])
    route = None
    if r["route_sha256"]:
        require(
            report["exported"] is True
            and not report["cuts"]
            and report["diagnostics"]["integrity"] == "consistent",
            "路线语义未确认",
        )
        checked(analysis, "route.json", r["route_sha256"])
        route = checked(folder, "route.json", r["route_sha256"])
    return r, image, route
