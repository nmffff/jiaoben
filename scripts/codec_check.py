"""仅核对 PyAV 运行库技术属性，不判定分发权。"""

import json
import shlex
from pathlib import Path

import av
import av._core


def inspect_runtime() -> dict:
    libraries = av._core.library_meta
    flags = set()
    for data in libraries.values():
        flags.update(shlex.split(data["configuration"]))
    prohibited = sorted(
        flags
        & {"--enable-gpl", "--enable-nonfree", "--enable-libx264", "--enable-libx265"}
    )
    external = []
    for name in ("libx264", "libx265"):
        try:
            av.codec.Codec(name, "w")
        except av.codec.codec.UnknownCodecError:
            continue
        external.append(name)
    missing = []
    for name, mode in (
        ("mjpeg", "r"),
        ("mjpeg", "w"),
        ("mpeg4", "r"),
        ("mpeg4", "w"),
        ("h264", "r"),
        ("hevc", "r"),
        ("vp9", "r"),
    ):
        try:
            av.codec.Codec(name, mode)
        except av.codec.codec.UnknownCodecError:
            missing.append([name, mode])
    maps = Path("/proc/self/maps")
    linked = []
    if maps.is_file():
        linked = sorted(
            {
                Path(line.split()[-1]).name
                for line in maps.read_text().splitlines()
                if any(token in line for token in ("libavcodec", "libx264", "libx265"))
            }
        )
    issues = any("libx26" in item for item in linked) or bool(
        prohibited or external or missing
    )
    licenses = sorted({data["license"] for data in libraries.values()})
    return {
        "ffmpeg": av._core.ffmpeg_version_info,
        "pyav": av.__version__,
        "licenses": licenses,
        "flagged": prohibited,
        "external_encoders": external,
        "missing": missing,
        "loaded_linux": linked,
        "candidate": not issues
        and "--enable-shared" in flags
        and bool(licenses)
        and all("LGPL" in name for name in licenses),
        "release_approved": False,
    }


if __name__ == "__main__":
    print(json.dumps(inspect_runtime(), indent=2))
