"""只读校验本地授权记录及逐帧真值。校验通过不代表法律授权已核实。"""

import hashlib
import math
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit


def require(ok: bool, field: str) -> None:
    if not ok:
        raise ValueError(f"数据准入失败 · {field}")


def local_file(root: Path, record: dict, name: str) -> str:
    relative = record.get(name)
    require(isinstance(relative, str) and bool(relative), name)
    path = (root / relative).resolve()
    require(
        not Path(relative).is_absolute()
        and path.is_relative_to(root)
        and path.is_file(),
        name,
    )
    with path.open("rb") as fp:
        digest = hashlib.file_digest(fp, "sha256").hexdigest()
    require(record.get(name + "_sha256") == digest, name + " 摘要")
    return digest


def validate(root: Path, manifest: dict) -> dict[str, int]:
    """拒绝跨集复用同一来源、同一文件或同一地图楼层。"""
    root = root.resolve()
    require(isinstance(manifest, dict) and manifest.get("schema") == 1, "版本")
    records = manifest.get("sources")
    require(isinstance(records, list) and bool(records), "来源")
    groups = {}
    counts = {"train": 0, "holdout": 0}
    seen = set()
    for r in records:
        require(isinstance(r, dict), "来源记录")
        for field in (
            "source_id",
            "name",
            "version",
            "map",
            "floor",
            "url",
            "permission",
            "reviewer",
            "quality",
            "acquired_utc",
        ):
            require(isinstance(r.get(field), str) and bool(r[field].strip()), field)
        url = urlsplit(r["url"])
        require(
            url.scheme == "https"
            and bool(url.hostname)
            and url.username is None
            and not url.query
            and not url.fragment,
            "来源链接",
        )
        acquired = datetime.fromisoformat(r["acquired_utc"])
        require(
            acquired.tzinfo is not None
            and acquired.utcoffset().total_seconds() == 0
            and acquired <= datetime.now(timezone.utc),
            "获取时间",
        )
        split = r.get("split")
        require(isinstance(split, str) and split in counts, "分组")
        use = "evaluation" if split == "holdout" else "training"
        require(
            r.get("approved") is True
            and isinstance(r.get("purposes"), list)
            and use in r["purposes"],
            "用途",
        )
        local_file(root, r, "evidence")
        digest = local_file(root, r, "media")
        for key in [
            ("origin", r["source_id"].strip()),
            ("url", r["url"]),
            ("hash", digest),
            ("area", r["map"].strip(), r["floor"].strip()),
        ]:
            require(groups.setdefault(key, split) == split, "留出集泄漏")
        frames = r.get("frames")
        require(isinstance(frames, list) and bool(frames), "逐帧真值")
        for f in frames:
            require(
                isinstance(f, dict) and type(f.get("ms")) is int and f["ms"] >= 0,
                "时间",
            )
            key = (digest, f["ms"])
            require(key not in seen, "重复帧")
            seen.add(key)
            require(
                f.get("reviewed") is True and isinstance(f.get("chests"), list), "复核"
            )
            for point in [f.get("position"), *f["chests"]]:
                require(
                    isinstance(point, list)
                    and len(point) == 2
                    and all(
                        type(x) in (int, float) and math.isfinite(x) and 0 <= x <= 1
                        for x in point
                    ),
                    "归一化坐标",
                )
            counts[split] += 1
    require(all(counts.values()), "训练集与留出集均需有标注")
    return counts


if __name__ == "__main__":
    import json
    import sys

    manifest_path = Path(sys.argv[1])
    print(
        json.dumps(
            validate(
                manifest_path.parent,
                json.loads(manifest_path.read_text(encoding="utf8")),
            )
        )
    )
