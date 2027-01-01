"""生成随测试包提供的依赖说明，不读取用户配置或环境变量。"""

import hashlib
import json
import shutil
import subprocess
import sys
from importlib.metadata import distribution
from pathlib import Path
from tempfile import TemporaryDirectory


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
            if sys.platform != "win32":
                continue
            with path.open("rb") as fp:
                if fp.read(2) != b"MZ":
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


def check_relocation(package: Path) -> None:
    """用已安装的同一轮子重新放置 DLL，在隔离副本验证中文路径与加载来源。"""
    dist = distribution("av")
    originals = {
        f.name: dist.locate_file(f)
        for f in dist.files or []
        if f.name.lower().startswith("avcodec-") and f.suffix.lower() == ".dll"
    }
    with TemporaryDirectory() as tmp:
        staged = Path(tmp) / "迁移测试"
        shutil.copytree(package, staged)
        replaced = []
        for path in staged.rglob("*.dll"):
            if path.name in originals:
                shutil.copyfile(originals[path.name], path)
                replaced.append(path.name)
        if not replaced:
            raise RuntimeError("未找到可重置的 PyAV 解码库")
        out = Path(tmp) / "report"
        subprocess.run(
            [str(staged / "GameVisionAgent.exe"), "--codec-probe", "--out", str(out)],
            check=True,
            timeout=90,
            cwd=tmp,
        )
        report = json.loads((out / "codec.json").read_text(encoding="utf8"))
        if not set(replaced).intersection(Path(p).name for p in report["modules"]):
            raise RuntimeError("解码库未从迁移目录加载")
        report["same_build_reinstalled"] = replaced
        (package / "notices/relocation.json").write_text(
            json.dumps(report, indent=2), encoding="utf8"
        )


if __name__ == "__main__":
    collect(Path(sys.argv[1]))
    if sys.platform == "win32":
        check_relocation(Path(sys.argv[1]))
