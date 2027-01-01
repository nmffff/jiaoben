"""仅在独立的 Windows CI 作业中构建候选。不会覆盖默认 PyAV 环境。"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

from scripts.packaged_predict import smoke
from scripts.pe_graph import fingerprint, write_graph

ROOT = Path.cwd()
SDK = ROOT / "sdk"
BIN = ROOT / "mini"
REPORT = ROOT / "candidate-report"
VERSION = "16.1.0"
SHA = "a094b4fd87a3721dacf02794d3d2c82b8d712c85b9534437e82a8a978c175ffd"


def build() -> None:
    # FFmpeg 导出的 .def 与 DLL 同源，生成 MSVC 可用的导入库。
    vswhere = (
        Path(os.environ["ProgramFiles(x86)"])
        / "Microsoft Visual Studio/Installer/vswhere.exe"
    )
    tool = subprocess.check_output(
        [
            vswhere,
            "-latest",
            "-products",
            "*",
            "-requires",
            "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
            "-find",
            "VC/Tools/MSVC/**/bin/Hostx64/x64/lib.exe",
        ],
        text=True,
    ).splitlines()[0]
    defs = list((SDK / "lib").glob("*.def"))
    if len(defs) != 7:
        raise RuntimeError(defs)
    for definition in defs:
        lib = definition.stem.split("-")[0]
        subprocess.run(
            [
                tool,
                "/machine:x64",
                f"/def:{definition}",
                f"/name:{definition.stem}.dll",
                f"/out:{SDK / 'lib' / lib}.lib",
            ],
            check=True,
        )
    archive = ROOT / "av.tar.gz"
    with urllib.request.urlopen(
        f"https://pypi.org/pypi/av/{VERSION}/json", timeout=45
    ) as f:
        (item,) = [r for r in json.load(f)["urls"] if r["packagetype"] == "sdist"]
    if item["digests"]["sha256"] != SHA or not item["url"].startswith(
        "https://files.pythonhosted.org/"
    ):
        raise ValueError("PyAV 来源不一致")
    with urllib.request.urlopen(item["url"], timeout=90) as f:
        raw = f.read(8 * 1024**2)
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError("PyAV 源码摘要不一致")
    archive.write_bytes(raw)
    with tarfile.open(archive) as src:
        src.extractall(ROOT / "pyav-source", filter="data")
    source = ROOT / "pyav-source" / f"av-{VERSION}"
    subprocess.run(
        [
            sys.executable,
            "setup.py",
            f"--ffmpeg-dir={SDK}",
            "build_ext",
            "-j",
            "3",
            "bdist_wheel",
        ],
        cwd=source,
        check=True,
    )
    (wheel,) = (source / "dist").glob("*.whl")
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--no-deps", wheel], check=True
    )
    import sysconfig

    # 只影响本次作业的临时 Python 虚拟环境。打包后另在无此路径的进程内校验。
    if sys.prefix == sys.base_prefix:
        raise RuntimeError("须使用独立虚拟环境")
    (Path(sysconfig.get_path("purelib")) / "candidate.pth").write_text(
        f"import os; os._candidate_dir = os.add_dll_directory({str(BIN)!r})\n",
        encoding="utf8",
    )
    REPORT.mkdir()
    shutil.copy(SDK / "COPYING.LGPLv2.1", REPORT)
    shutil.copy(source / "LICENSE.txt", REPORT / "PyAV-LICENSE.txt")
    shutil.copy("minimal.json", REPORT)
    links = {}
    for definition in defs:
        library = SDK / "lib" / (definition.stem.split("-")[0] + ".lib")
        links[definition.stem.lower() + ".dll"] = dict(
            exports_sha256=fingerprint(definition),
            import_lib_sha256=fingerprint(library),
        )
    provenance = dict(
        sdist=item["url"],
        source_sha256=SHA,
        wheel_sha256=fingerprint(wheel),
        links=links,
        ffmpeg="https://codeload.github.com/FFmpeg/FFmpeg/tar.gz/refs/tags/n8.0.1",
        ffmpeg_sha256="679aa13a19415d5ddab91e580084e3ab20c963c8240001e5cbb955a97bdd81b1",
    )
    (REPORT / "link-inputs.json").write_text(
        json.dumps(provenance, indent=2), encoding="utf8"
    )


def pe_imports(path: Path) -> dict:
    import pefile

    keys = ("IMPORT", "DELAY_IMPORT")
    with pefile.PE(str(path), fast_load=True) as pe:
        pe.parse_data_directories(
            directories=[
                pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_" + k] for k in keys
            ]
        )
        return {
            k.lower(): sorted(
                {e.dll.decode("ascii") for e in getattr(pe, "DIRECTORY_ENTRY_" + k, [])}
            )
            for k in keys
        }


def opencv_files(folder: Path, entries: list[dict]) -> list[dict]:
    files = []
    for entry in entries:
        rel = Path(entry["file"].lower())
        if rel.suffix not in (".dll", ".pyd") or not (
            rel.name.startswith(("opencv", "cv2"))
            or "cv2" in rel.parts
            or "ffmpeg" in rel.name
        ):
            continue
        path = folder / entry["file"]
        with path.open("rb") as fp:
            if hashlib.file_digest(fp, "sha256").hexdigest() != entry["sha256"]:
                raise ValueError("OpenCV 摘要不匹配")
        files.append({**entry, **pe_imports(path)})
    if not any(Path(f["file"]).match("cv2*.pyd") and f["import"] for f in files):
        raise ValueError("缺少 cv2 扩展或 PE 导入")
    return files


def default_evidence(folder: Path) -> None:
    notices = folder / "notices"
    probe = json.loads((notices / "relocation.json").read_text(encoding="utf8"))
    audit = json.loads((notices / "binary-audit.json").read_text(encoding="utf8"))
    evidence = dict(
        **probe["opencv"],
        binaries=opencv_files(folder, audit["binaries"]),
        release_approved=False,
    )
    write_graph(folder, audit["binaries"], pe_imports, notices / "pe-graph.json")
    print("Default OpenCV", json.dumps(evidence))
    if evidence["ffmpeg_available"] and not evidence["runtime_backend_verified"]:
        raise ValueError("默认 FFmpeg 可用但实载证据不足")
    (notices / "opencv.json").write_text(
        json.dumps(evidence, indent=2), encoding="utf8"
    )


def verify() -> None:
    from scripts.notices import collect

    folder = ROOT / "candidate" / "GameVisionAgent"
    removed = {}
    for dll in folder.rglob("opencv_videoio_ffmpeg*.dll"):
        with dll.open("rb") as fp:
            removed[dll.relative_to(folder).as_posix()] = hashlib.file_digest(
                fp, "sha256"
            ).hexdigest()
        (ROOT / "excluded").mkdir(exist_ok=True)
        dll.rename(ROOT / "excluded" / dll.name)
    collect(folder)
    manifest = folder / "notices" / "binary-audit.json"
    shutil.copy(manifest, REPORT)
    shutil.copy(manifest.parent / "versions.json", REPORT)
    for name in ("LICENSE", "LICENSE-3RD-PARTY"):
        shutil.copy(manifest.parent / f"opencv-python-headless-{name}.txt", REPORT)
    exe = folder / "GameVisionAgent.exe"
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    for mode in ("codec-probe", "gui-smoke"):
        subprocess.run(
            [exe, "--" + mode, "--out", REPORT / mode], check=True, timeout=150, env=env
        )
    if not (REPORT / "gui-smoke/preview.png").is_file():
        raise ValueError("目录包窗口验证失败")
    probe = json.loads((REPORT / "codec-probe/codec.json").read_text(encoding="utf8"))
    modules = probe["modules"]
    audit = json.loads(manifest.read_text(encoding="utf8"))
    evidence = json.loads((REPORT / "minimal.json").read_text(encoding="utf8"))
    graph = write_graph(folder, audit["binaries"], pe_imports, REPORT / "pe-graph.json")
    links = json.loads((REPORT / "link-inputs.json").read_text(encoding="utf8"))[
        "links"
    ]
    imports = {
        dll.lower()
        for name, node in graph["nodes"].items()
        if "/av/" in name.lower() and name.lower().endswith(".pyd")
        for dll in node["edges"]
    }
    linked = sorted(imports & links.keys())
    if not any(lib.startswith("avcodec-") for lib in linked):
        raise ValueError("找不到 PyAV 对源码构建解码库的直接导入")
    print("PyAV direct DLL linkage", linked)
    loaded = {
        Path(r["file"]).name: r["sha256"]
        for r in audit["binaries"]
        if r["file"] in modules
    }
    expected = {name: m["sha256"] for name, m in evidence["modules"].items()}
    if loaded != expected or any(
        "x264" in p.lower() or "x265" in p.lower() for p in audit["review"]
    ):
        raise ValueError((loaded, expected))
    opencv = dict(
        **probe["opencv"],
        binaries=opencv_files(folder, audit["binaries"]),
        scope="Single CAP_FFMPEG probe only. Other backends and embedded codecs remain unaudited.",
    )
    opencv["excluded_plugins"] = removed
    if opencv["ffmpeg_available"] or opencv["sample_decoded"] or len(loaded) != 7:
        raise ValueError("候选未隔离 OpenCV FFmpeg 或七库不完整")
    print("OpenCV evidence", json.dumps(opencv))
    smoke([str(exe)], REPORT / "score.json")
    clips = [
        ROOT / "playback-fixtures" / ("sample." + ext) for ext in ("mp4", "mkv", "avi")
    ]
    subprocess.run(
        [exe, "--check-playback", *clips, "--out", REPORT],
        check=True,
        timeout=180,
        env=env,
    )
    playback = json.loads((REPORT / "playback.json").read_text(encoding="utf8"))
    if len(playback) != 3 or any(
        row["frames"] != 40 or abs(row["last"] - 1.56) > 0.001 for row in playback
    ):
        raise ValueError("候选多格式回放失败")
    print("Candidate MP4 MKV AVI", [row["frames"] for row in playback])
    (REPORT / "verified.json").write_text(
        json.dumps(
            dict(
                opencv=opencv,
                pyav_direct_imports=linked,
                pyav_seven_dlls_verified=len(loaded) == 7,
                loaded=loaded,
                pyav_source=SHA,
                release_approved=False,
            ),
            indent=2,
        ),
        encoding="utf8",
    )


if __name__ == "__main__":
    if sys.platform == "win32" and sys.argv[1] == "default":
        default_evidence(Path(sys.argv[2]))
        sys.exit(0)
    if sys.platform != "win32" or sys.prefix == sys.base_prefix:
        raise RuntimeError("仅用于 Windows 独立虚拟环境")
    {"build": build, "verify": verify}[sys.argv[1]]()
