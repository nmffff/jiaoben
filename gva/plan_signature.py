"""离线 SSHSIG，信任锚只取自调用者独立保管的 Ed25519 公钥。"""

import base64
import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from .dataset import require

NAMESPACE = "gamevision-verified-landmarks-v2"
TOOL = (
    Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32/OpenSSH/ssh-keygen.exe"
    if sys.platform == "win32"
    else Path("/usr/bin/ssh-keygen")
)


def authenticate(plan: bytes, key: Path, signature: Path) -> str:
    require(TOOL.is_absolute() and TOOL.is_file(), "缺少系统 OpenSSH 验签工具")
    require(
        key.stat().st_size <= 4096 and signature.stat().st_size <= 16384, "验签文件过大"
    )
    match = re.fullmatch(
        rb"ssh-ed25519 ([A-Za-z0-9+/]{68})(?: [^\r\n]*)?\r?\n?", key.read_bytes()
    )
    require(match is not None, "需单行 Ed25519 公钥")
    blob = match[1]
    raw = signature.read_bytes()
    require(
        raw.startswith(b"-----BEGIN SSH SIGNATURE-----")
        and raw.count(b"-----BEGIN") == 1
        and raw.rstrip().endswith(b"-----END SSH SIGNATURE-----"),
        "签名格式",
    )
    with TemporaryDirectory() as tmp:
        trusted = Path(tmp) / "allowed"
        trusted.write_bytes(b"review ssh-ed25519 " + blob + b"\n")
        sig = Path(tmp) / "plan.sig"
        sig.write_bytes(raw)
        try:
            subprocess.run(
                [
                    str(TOOL),
                    "-Y",
                    "verify",
                    "-f",
                    str(trusted),
                    "-I",
                    "review",
                    "-n",
                    NAMESPACE,
                    "-s",
                    str(sig),
                ],
                input=plan,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=True,
                timeout=10,
            )
        except subprocess.SubprocessError as exc:
            raise ValueError("审核签名未通过") from exc
    return "SHA256:" + base64.b64encode(
        hashlib.sha256(base64.b64decode(blob)).digest()
    ).decode().rstrip("=")
