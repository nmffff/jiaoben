"""生成随测试包提供的依赖说明，不读取用户配置或环境变量。"""

import json
import shutil
import sys
from importlib.metadata import distribution
from pathlib import Path


def collect(package: Path) -> None:
    folder = package / "notices"
    folder.mkdir(parents=True, exist_ok=True)
    docs = Path(__file__).resolve().parents[1] / "docs"
    shutil.copyfile(docs / "THIRD_PARTY.md", folder / "THIRD_PARTY.md")
    for name in ("LGPL-3", "GPL-3"):
        shutil.copyfile(docs / "licenses" / name, folder / (name + ".txt"))
    python = Path(sys.base_prefix) / "LICENSE.txt"
    if not python.exists():
        python = (
            Path(sys.base_prefix)
            / "lib"
            / f"python{sys.version_info.major}.{sys.version_info.minor}"
            / "LICENSE.txt"
        )
    shutil.copyfile(python, folder / "Python.txt")
    versions = {"python": sys.version.split()[0]}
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
        versions[name] = dist.version
        for f in dist.files or []:
            if ".dist-info/" in str(f) and f.name.lower().startswith(
                ("license", "copying")
            ):
                shutil.copyfile(dist.locate_file(f), folder / f"{name}-{f.stem}.txt")
    (folder / "versions.json").write_text(
        json.dumps(versions, indent=2), encoding="utf8"
    )


if __name__ == "__main__":
    collect(Path(sys.argv[1]))
