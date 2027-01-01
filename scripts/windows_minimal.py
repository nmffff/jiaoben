"""枚举实际 DLL 中的编码器，并核验配置。只写报告，不发布二进制。"""

import ctypes
import hashlib
import json
import os
from pathlib import Path


def decode_probe(codec: ctypes.CDLL, util: ctypes.CDLL) -> None:
    """通过公开的 FFmpeg API 解码原创 JPEG，不读取内部结构布局。"""
    from io import BytesIO

    from PIL import Image

    stream = BytesIO()
    Image.new("RGB", (64, 48), (57, 117, 203)).save(stream, format="JPEG")
    raw = stream.getvalue()
    ptr = ctypes.c_void_p
    ref = ctypes.POINTER(ptr)
    integer = ctypes.c_int

    def bind(lib: ctypes.CDLL, name: str, result, *args):
        fn = getattr(lib, name)
        fn.argtypes = list(args)
        fn.restype = result
        return fn

    decoder = bind(codec, "avcodec_find_decoder_by_name", ptr, ctypes.c_char_p)(
        b"mjpeg"
    )
    if not decoder:
        raise RuntimeError("缺少 MJPEG 解码器")
    ctx = ptr(bind(codec, "avcodec_alloc_context3", ptr, ptr)(decoder))
    pkt = ptr(bind(codec, "av_packet_alloc", ptr)())
    frame = ptr(bind(util, "av_frame_alloc", ptr)())
    buf = None
    try:
        if not (ctx and pkt and frame):
            raise MemoryError
        if bind(codec, "avcodec_open2", integer, ptr, ptr, ptr)(ctx, decoder, None) < 0:
            raise RuntimeError("打开解码器失败")
        buf = bind(util, "av_mallocz", ptr, ctypes.c_size_t)(len(raw) + 64)
        if not buf:
            raise MemoryError
        ctypes.memmove(buf, raw, len(raw))
        if (
            bind(codec, "av_packet_from_data", integer, ptr, ptr, integer)(
                pkt, buf, len(raw)
            )
            < 0
        ):
            raise RuntimeError("创建数据包失败")
        buf = None
        if (
            bind(codec, "avcodec_send_packet", integer, ptr, ptr)(ctx, pkt) < 0
            or bind(codec, "avcodec_receive_frame", integer, ptr, ptr)(ctx, frame) < 0
        ):
            raise RuntimeError("未解出测试帧")
    finally:
        if buf:
            bind(util, "av_free", None, ptr)(buf)
        bind(util, "av_frame_free", None, ref)(ctypes.byref(frame))
        bind(codec, "av_packet_free", None, ref)(ctypes.byref(pkt))
        bind(codec, "avcodec_free_context", None, ref)(ctypes.byref(ctx))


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
        for name in (
            "avutil",
            "avcodec",
            "avformat",
            "swscale",
            "swresample",
            "avfilter",
            "avdevice",
        ):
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
        decode_probe(codec, dlls["avutil"])
    return dict(
        mjpeg_frame_decoded=True,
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
