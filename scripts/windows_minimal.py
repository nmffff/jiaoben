"""枚举实际 DLL 中的编码器，并核验配置。只写报告，不发布二进制。"""

import ctypes
import hashlib
import json
import os
from pathlib import Path


def audit(root: Path) -> dict:
    modules = {}
    dlls = {}
    dependencies = {}
    for dll in root.glob("*.dll"):
        imports = (
            dll.with_suffix(".dll.imports").read_text(encoding="ascii").splitlines()
        )
        if any("x264" in dep.lower() or "x265" in dep.lower() for dep in imports):
            raise ValueError("禁止依赖受限编码器")
        dependencies[dll.name] = dict(
            imports=imports, sha256=hashlib.sha256(dll.read_bytes()).hexdigest()
        )
    with os.add_dll_directory(str(root)):
        for name in ("avutil", "avcodec", "avformat"):
            (path,) = root.glob(name + "-*.dll")
            lib = ctypes.CDLL(str(path))
            dlls[name] = lib
            info = {}
            for field in ("license", "configuration"):
                func = getattr(lib, name + "_" + field)
                func.restype = ctypes.c_char_p
                info[field] = func().decode()
            flags = info["configuration"].split()
            if (
                "LGPL" not in info["license"]
                or "--enable-shared" not in flags
                or any(
                    x.startswith(("--enable-gpl", "--enable-nonfree", "--enable-lib"))
                    for x in flags
                )
            ):
                raise ValueError("构建配置超出候选范围")
            modules[path.name] = dict(
                info, sha256=hashlib.sha256(path.read_bytes()).hexdigest()
            )
        codec = dlls["avcodec"]
        iterate = codec.av_codec_iterate
        iterate.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
        iterate.restype = ctypes.c_void_p
        is_encoder = codec.av_codec_is_encoder
        is_encoder.argtypes = [ctypes.c_void_p]
        cursor = ctypes.c_void_p()
        encoders = []
        decoders = []
        while ptr := iterate(ctypes.byref(cursor)):
            name = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_char_p))[0].decode()
            (encoders if is_encoder(ptr) else decoders).append(name)
        if sorted(encoders) != ["mjpeg"] or not {
            "mjpeg",
            "mpeg4",
            "h264",
            "hevc",
            "vp9",
        }.issubset(decoders):
            raise ValueError((encoders, decoders))
    return dict(
        dependencies=dependencies,
        modules=modules,
        encoders=encoders,
        decoders=decoders,
        release_approved=False,
    )


if __name__ == "__main__":
    Path("minimal.json").write_text(
        json.dumps(audit(Path("mini").resolve()), indent=2), encoding="utf8"
    )
