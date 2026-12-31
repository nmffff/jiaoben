"""比较两个独立 Windows 构建实际加载的解码库。"""

import json
import sys
from pathlib import Path


def evidence(package: Path) -> dict:
    folder = package / "notices"
    audit = json.loads((folder / "binary-audit.json").read_text(encoding="utf8"))
    probe = json.loads((folder / "relocation.json").read_text(encoding="utf8"))
    digests = {
        entry["sha256"]
        for entry in audit["binaries"]
        if entry["file"] in probe["modules"]
        and Path(entry["file"]).name.lower().startswith("avcodec-")
    }
    if len(digests) != 1:
        raise ValueError("加载的解码库不唯一或证据缺失")
    return dict(
        pyav=audit["pyav"], ffmpeg=audit["ffmpeg"], avcodec_sha256=digests.pop()
    )


def compare(first: Path, second: Path) -> dict:
    a, b = evidence(first), evidence(second)
    if any(a[k] == b[k] for k in a):
        raise ValueError("版本或解码库哈希相同，不能证明替代构建")
    return dict(primary=a, alternative=b, release_approved=False)


if __name__ == "__main__":
    report = compare(Path(sys.argv[1]), Path(sys.argv[2]))
    Path(sys.argv[3]).write_text(json.dumps(report, indent=2), encoding="utf8")
