"""枚举包内 PE 静态依赖。仅解析文件，不加载 DLL 或查找外部路径。"""

import hashlib
import json
from collections import defaultdict
from importlib.metadata import distribution
from pathlib import Path


def fingerprint(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def graph(folder: Path, entries: list[dict], inspect) -> dict:
    by_name = defaultdict(list)
    nodes = {}
    hashes = defaultdict(list)
    for name in (
        "numpy",
        "av",
        "opencv-python-headless",
        "pillow",
        "PySide6-Essentials",
        "shiboken6",
        "pyinstaller",
    ):
        dist = distribution(name)
        for item in dist.files or []:
            if item.suffix.lower() in (".dll", ".exe", ".pyd"):
                target = Path(dist.locate_file(item))
                if target.is_file():
                    hashes[fingerprint(target)].append(
                        dict(distribution=name, version=dist.version, path=item.name)
                    )
    for entry in entries:
        name = entry["file"]
        path = folder / name
        if fingerprint(path) != entry["sha256"]:
            raise ValueError("PE 文件摘要漂移")
        by_name[path.name.lower()].append(name)
        nodes[name] = dict(
            **entry, **inspect(path), distribution_matches=hashes[entry["sha256"]]
        )
    external = set()
    for node in nodes.values():
        node["edges"] = {}
        for dep in set(node["import"] + node["delay_import"]):
            matches = by_name.get(dep.lower(), [])
            node["edges"][dep] = matches
            if not matches:
                external.add(dep)
    return dict(
        nodes=nodes,
        external_or_unresolved=sorted(external),
        ambiguous={k: v for k, v in by_name.items() if len(v) > 1},
        scope="Static basename candidates only. No runtime or license inference.",
        release_approved=False,
    )


def write_graph(folder: Path, entries: list[dict], inspect, dest: Path) -> dict:
    data = graph(folder, entries, inspect)
    print(
        "PE inventory",
        len(data["nodes"]),
        "outside or unresolved",
        len(data["external_or_unresolved"]),
        "ambiguous",
        len(data["ambiguous"]),
    )
    dest.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf8")
    return data
