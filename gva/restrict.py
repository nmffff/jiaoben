"""仅限 Linux x86-64 预测子进程。Landlock 限制后续文件打开，不改变账户。"""

import ctypes as c
import os
import platform
import sys
from pathlib import Path


def restrict_files(inbox: Path, stage: Path) -> None:
    if (
        sys.platform != "linux"
        or platform.machine() != "x86_64"
        or c.sizeof(c.c_void_p) != 8
    ):
        raise OSError("需要 Linux x86-64 Landlock ABI 3+")
    libc = c.CDLL(None, use_errno=True)
    libc.syscall.restype = c.c_long

    def call(number: int, *args) -> int:
        result = libc.syscall(number, *args)
        if result < 0:
            raise OSError(c.get_errno(), os.strerror(c.get_errno()))
        return result

    # Linux UAPI landlock.h，ABI 3 包括 REFER 和 TRUNCATE。
    if call(444, 0, 0, 1) < 3:
        raise OSError("Landlock ABI 过低")
    mask = c.c_uint64((1 << 15) - 1)
    rules = call(444, c.byref(mask), c.sizeof(mask), 0)
    try:

        class Beneath(c.Structure):
            _pack_ = 1
            _fields_ = [("allowed", c.c_uint64), ("parent", c.c_int32)]

        read = (1 << 2) | (1 << 3)
        write = (1 << 1) | (1 << 8) | (1 << 14)
        for folder, rights in ((inbox, read), (stage, read | write)):
            fd = os.open(folder, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                rule = Beneath(rights, fd)
                call(445, rules, 1, c.byref(rule), 0)
            finally:
                os.close(fd)
        if libc.prctl(38, 1, 0, 0, 0) != 0:
            raise OSError("无法设置 no_new_privs")
        call(446, rules, 0)
    finally:
        os.close(rules)
