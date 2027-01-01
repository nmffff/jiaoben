"""仅 Windows 预测子进程的文件 I/O 线程降权。不会更改账户或原始文件 ACL。"""

import ctypes as c
import os
import re
import secrets
from ctypes import wintypes as wt
from pathlib import Path

from .dataset import require
from .video import reserve


def snapshot(root: Path, copy: Path) -> None:
    require(not root.is_symlink() and not root.is_junction(), "入口链接")
    copy.mkdir()
    total = 0
    for i, p in enumerate(root.iterdir()):
        require(
            i < 270
            and re.fullmatch(
                r"(?:tasks|assets)\.json|[0-9a-f]{64}\.(?:png|video)", p.name
            )
            is not None,
            "隔离输入范围",
        )
        info = p.lstat()
        require(
            p.is_file()
            and not p.is_symlink()
            and not getattr(info, "st_file_attributes", 0) & 0x400
            and info.st_nlink == 1,
            "隔离输入链接",
        )
        total += info.st_size
        require(total <= 8 * 1024**3, "隔离副本超过 8 GiB")
        reserve(copy, info.st_size + 32 * 1024**2)
        with p.open("rb") as src, (copy / p.name).open("xb") as dst:
            require(os.path.samestat(info, os.fstat(src.fileno())), "隔离源变化")
            remaining = info.st_size
            while remaining:
                block = src.read(min(remaining, 1024**2))
                require(bool(block), "隔离源截断")
                dst.write(block)
                remaining -= len(block)
            require(not src.read(1), "隔离源增长")


def grant(path: Path, sid: str, rights: int) -> None:
    """仅合并临时对象 DACL，使用二进制 SID，不进行账户名解析。"""

    class Trustee(c.Structure):
        _fields_ = [
            ("multiple", c.c_void_p),
            ("operation", wt.DWORD),
            ("form", wt.DWORD),
            ("kind", wt.DWORD),
            ("name", c.c_void_p),
        ]

    class Entry(c.Structure):
        _fields_ = [
            ("rights", wt.DWORD),
            ("mode", wt.DWORD),
            ("inherit", wt.DWORD),
            ("trustee", Trustee),
        ]

    adv = c.WinDLL("advapi32", use_last_error=True)
    kernel = c.WinDLL("kernel32", use_last_error=True)
    key = c.c_wchar_p(str(path))
    descriptor = c.c_void_p()
    old = c.c_void_p()
    acl = c.c_void_p()
    ptr = c.c_void_p()

    def check(code):
        if code:
            raise c.WinError(code)

    try:
        if not adv.ConvertStringSidToSidW(c.c_wchar_p(sid), c.byref(ptr)):
            raise c.WinError(c.get_last_error())
        check(
            adv.GetNamedSecurityInfoW(
                key, 1, 4, None, None, c.byref(old), None, c.byref(descriptor)
            )
        )
        if not old:
            raise PermissionError("临时目录缺少 DACL")
        entry = Entry(rights, 1, 3, Trustee(None, 0, 0, 0, ptr))
        check(adv.SetEntriesInAclW(1, c.byref(entry), old, c.byref(acl)))
        check(adv.SetNamedSecurityInfoW(key, 1, 4, None, None, acl, None))
    finally:
        for address in (descriptor, acl, ptr):
            if address:
                kernel.LocalFree(address)


def lower_thread(sid: str) -> None:
    adv = c.WinDLL("advapi32", use_last_error=True)
    kernel = c.WinDLL("kernel32", use_last_error=True)

    class Group(c.Structure):
        _fields_ = [("sid", c.c_void_p), ("attributes", wt.DWORD)]

    def ok(success):
        if not success:
            raise c.WinError(c.get_last_error())

    ptr = c.c_void_p()
    original = wt.HANDLE()
    restricted = wt.HANDLE()
    ok(adv.ConvertStringSidToSidW(c.c_wchar_p(sid), c.byref(ptr)))
    try:
        ok(
            adv.OpenProcessToken(
                wt.HANDLE(-1), 0x0002 | 0x0008 | 0x0004, c.byref(original)
            )
        )
        group = Group(ptr, 0)
        ok(
            adv.CreateRestrictedToken(
                original, 1, 0, None, 0, None, 1, c.byref(group), c.byref(restricted)
            )
        )
        ok(adv.IsTokenRestricted(restricted))
        ok(adv.ImpersonateLoggedOnUser(restricted))
    finally:
        for handle in (restricted, original):
            if handle:
                kernel.CloseHandle(handle)
        kernel.LocalFree(ptr)


def isolate(root: Path, stage: Path) -> Path:
    inbox = stage.parent / "input"
    probe = stage.parent / "denied.txt"
    probe.write_bytes(b"synthetic permission probe")
    snapshot(root, inbox)
    sid = "S-1-5-21-" + "-".join(str(secrets.randbits(31)) for _ in range(3)) + "-1001"
    grant(inbox, sid, 0x1200A9)
    grant(stage, sid, 0x1301BF)
    inbox = inbox.resolve(strict=True)
    for item in inbox.iterdir():
        require(item.resolve(strict=True).parent == inbox, "隔离副本目录变化")
    from concurrent.futures import ThreadPoolExecutor

    # 工作线程不自动继承调用线程令牌，必须在读取文件前显式降权。
    with ThreadPoolExecutor(
        max_workers=1, initializer=lower_thread, initargs=(sid,)
    ) as pool:
        pool.submit(verify_access, inbox, probe).result(timeout=15)
    lower_thread(sid)
    verify_access(inbox, probe)
    return inbox


def verify_access(inbox: Path, probe: Path) -> None:
    # 先测试可读与拒绝边界，任何异常都终止本次预测。
    for file, mode in (
        (probe, "rb"),
        (inbox / "tasks.json", "ab"),
        (inbox / "blocked", "xb"),
    ):
        try:
            with file.open(mode):
                pass
        except PermissionError:
            continue
        raise PermissionError("权限探针未拒绝")
    with (inbox / "tasks.json").open("rb") as fp:
        require(bool(fp.read(1)), "隔离输入不可读")
    print(
        "Windows restricted I/O: denied external read, input append and creation",
        flush=True,
    )
