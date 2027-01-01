"""显式回收中断的私有预测目录。只删除有同一文件硬链接凭据的未提交数据。"""

import os
import re
import stat
import sys
from contextlib import contextmanager
from pathlib import Path

from .dataset import require

PREFIX = ".gva-predict-"


@contextmanager
def lease(root: Path, role: str, create=False):
    path = root / role
    with path.open("x+b" if create else "r+b") as fp:
        if create:
            fp.write(b"GVA1")
            fp.flush()
        fp.seek(0)
        if sys.platform == "win32":
            import msvcrt

            msvcrt.locking(fp.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(fp, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(fp.read() == b"GVA1", "任务标记无效")
        yield


def mark(root: Path):
    """仅在写入期登记数据文件。文件系统不支持硬链接时不启用恢复。"""
    if (root / "proof").exists():
        return
    files = owned(root)
    if not {"result/rows", "result/trace"} <= files.keys():
        return
    proof = root / "proof"
    proof.mkdir()
    for name, path in files.items():
        require(regular(path, 1), "异常暂存链接")
        path_guard = proof / name.replace("/", "_")
        try:
            os.link(path, path_guard)
        except OSError:
            return


def regular(path: Path, links: int) -> bool:
    info = path.lstat()
    return (
        stat.S_ISREG(info.st_mode)
        and info.st_nlink == links
        and not getattr(info, "st_file_attributes", 0) & 0x400
    )


def directory(path: Path):
    info = path.lstat()
    require(
        stat.S_ISDIR(info.st_mode)
        and not getattr(info, "st_file_attributes", 0) & 0x400,
        "暂存目录链接",
    )


def owned(root: Path):
    files = {}
    for folder, pattern in (
        ("result", "rows|trace"),
        ("input", r"(?:tasks|assets)\.json|[0-9a-f]{64}\.(?:video|png)"),
    ):
        sub = root / folder
        if not sub.exists():
            continue
        directory(sub)
        for item in sub.iterdir():
            if re.fullmatch(pattern, item.name):
                files[folder + "/" + item.name] = item
    if (root / "denied.txt").exists():
        files["denied.txt"] = root / "denied.txt"
    return files


def recover(root: Path):
    directory(root)
    require(
        re.fullmatch(r"\.gva-predict-[a-z0-9_]{8,32}", root.name) is not None,
        "目录标识",
    )
    require(
        all(
            regular(root / k, 1) and (root / k).stat().st_size == 4
            for k in ("owner", "worker")
        ),
        "任务锁",
    )
    with lease(root, "owner"), lease(root, "worker"):
        directory(root / "proof")
        files = owned(root)
        require({"result/rows", "result/trace"} <= files.keys(), "缺少登记")
        dirs = [root / "result", root / "proof"]
        if (root / "input").exists():
            dirs.append(root / "input")
        expected = {root / "owner", root / "worker", *dirs, *files.values()}
        pairs = []
        for name, path in files.items():
            guard = root / "proof" / name.replace("/", "_")
            require(
                regular(path, 2) and regular(guard, 2) and guard.samefile(path),
                "所有权不符",
            )
            expected.add(guard)
            pairs.append((path, guard))
        require(
            {p for folder in [root, *dirs] for p in folder.iterdir()} == expected,
            "含未登记文件",
        )
        for path, guard in pairs:
            require(guard.samefile(path), "文件已替换")
            path.unlink()
            guard.unlink()
        for folder in dirs:
            folder.rmdir()
    for role in ("owner", "worker"):
        (root / role).unlink()
    root.rmdir()


def guarded_worker(target, root, model, stage, restricted, gate):
    with lease(stage.parent, "worker"):
        target(root, model, stage, restricted, gate)
