"""在 Windows 目录测试包内检查已加载模块，不加载外部 DLL。"""

import ctypes
import hashlib
import json
from ctypes import wintypes
from pathlib import Path


def opencv_info() -> dict:
    import cv2

    build = cv2.getBuildInformation()
    section = (
        build.replace("\r\n", "\n")
        .partition("Video I/O:")[2]
        .split("\n\n", 1)[0]
        .strip()
    )
    if not any(line.strip().startswith("FFMPEG:") for line in section.splitlines()):
        raise RuntimeError("缺少 OpenCV 视频后端构建信息")
    return dict(
        version=cv2.__version__,
        video_io=section,
        build_sha256=hashlib.sha256(build.encode()).hexdigest(),
        encoder_allowlist_verified=False,
        runtime_backend_verified=False,
    )


def verify(package: Path, sample: Path) -> dict:
    import cv2

    info = opencv_info()
    # 仅探测合成 AVI，不允许自动回退到系统后端。
    cap = cv2.VideoCapture(str(sample), cv2.CAP_FFMPEG)
    info["ffmpeg_available"] = cv2.videoio_registry.hasBackend(cv2.CAP_FFMPEG)
    info["sample_decoded"] = bool(cap.isOpened() and cap.read()[0])
    info["sample_backend"] = cap.getBackendName() if cap.isOpened() else None
    info["loaded"] = []

    package = package.resolve()
    manifest = json.loads(
        (package / "notices/binary-audit.json").read_text(encoding="utf8")
    )
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = kernel.GetModuleHandleW
    handle.argtypes = [wintypes.LPCWSTR]
    handle.restype = wintypes.HMODULE
    filename = kernel.GetModuleFileNameW
    filename.argtypes = [wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD]
    filename.restype = wintypes.DWORD
    loaded = []
    for entry in manifest["binaries"]:
        rel = Path(entry["file"])
        opencv = rel.suffix.lower() in (".dll", ".pyd") and rel.name.lower().startswith(
            ("cv2", "opencv")
        )
        if not opencv and (
            rel.suffix.lower() != ".dll"
            or not rel.name.lower().startswith(
                (
                    "avcodec-",
                    "avformat-",
                    "avutil-",
                    "swscale-",
                    "swresample-",
                    "avfilter-",
                    "avdevice-",
                )
            )
        ):
            continue
        module = handle(rel.name)
        if not module:
            continue
        buf = ctypes.create_unicode_buffer(32768)
        n = filename(module, buf, len(buf))
        if not 0 < n < len(buf):
            raise OSError("读取动态库路径失败")
        path = Path(buf.value).resolve()
        if not path.is_relative_to(package):
            raise RuntimeError("解码库回退到包外路径")
        with path.open("rb") as fp:
            if hashlib.file_digest(fp, "sha256").hexdigest() != entry["sha256"]:
                raise RuntimeError("解码库与构建清单不一致")
        if path != (package / rel).resolve():
            raise RuntimeError("模块路径与清单不匹配")
        if opencv:
            info["loaded"].append(entry)
        else:
            loaded.append(path.relative_to(package).as_posix())
    if not any(Path(e["file"]).suffix.lower() == ".pyd" for e in info["loaded"]):
        raise RuntimeError("未核实 cv2 实载扩展")
    cap.release()
    info["runtime_backend_verified"] = (
        info["sample_decoded"]
        and info["sample_backend"] == "FFMPEG"
        and any("videoio_ffmpeg" in e["file"].lower() for e in info["loaded"])
    )
    if not any(Path(p).name.lower().startswith("avcodec-") for p in loaded):
        raise RuntimeError("未找到已加载的解码库")
    return {
        "opencv": info,
        "modules": sorted(set(loaded)),
        "release_approved": False,
    }
