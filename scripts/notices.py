"""生成随测试包提供的依赖说明，不读取用户配置或环境变量。"""

import hashlib
import json
import shutil
import sys
from importlib.metadata import distribution
from pathlib import Path


def inventory(package: Path) -> dict:
    import av
    import av._core

    files = []
    for path in sorted(package.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        if (
            path.suffix.lower() not in {".exe", ".dll", ".pyd", ".dylib"}
            and ".so" not in path.name
        ):
            continue
        with path.open("rb") as fp:
            digest = hashlib.file_digest(fp, "sha256").hexdigest()
        files.append({"file": path.relative_to(package).as_posix(), "sha256": digest})
    review = [
        entry["file"]
        for entry in files
        if any(
            token in entry["file"].lower()
            for token in ("x264", "x265", "ffmpeg", "avcodec")
        )
    ]
    return {
        "release_approved": False,
        "pyav": av.__version__,
        "ffmpeg": av._core.ffmpeg_version_info,
        "libraries": av._core.library_meta,
        "review": review,
        "binaries": files,
    }


def collect(package: Path) -> None:
    folder = package / "notices"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "binary-audit.json").write_text(
        json.dumps(inventory(package), indent=2), encoding="utf8"
    )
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
