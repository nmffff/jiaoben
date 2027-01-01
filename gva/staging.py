"""显式回收中断的私有预测目录。只删除有同一文件硬链接凭据的未提交数据。"""

import json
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
        require(
            fp.read(5) == b"GVA1"
            and os.path.samestat(os.fstat(fp.fileno()), path.stat()),
            "任务标记无效",
        )
        yield


def identity(path: Path) -> str:
    info = path.lstat()
    require(info.st_ino != 0, "文件系统不支持身份校验")
    return f"{info.st_dev}:{info.st_ino}"


def snapshot(root: Path) -> dict:
    """只收录白名单对象。未登记内容由回收前的全目录比对拦截。"""
    dirs = [root, root / "result", root / "proof"]
    for name in ("input", "publish"):
        if (root / name).exists():
            dirs.append(root / name)
    for folder in dirs:
        directory(folder)
    ids = {str(p.relative_to(root).as_posix()): identity(p) for p in dirs}
    for role in ("owner", "worker", "receipt"):
        require(regular(root / role, 1), "锁或凭据链接")
        ids[role] = identity(root / role)
    return dict(
        name=root.name,
        parent=identity(root.absolute().parent),
        ids=ids,
        guards={p.name: identity(p) for p in (root / "proof").iterdir()},
    )


def prepare(root: Path) -> None:
    (root / "proof").mkdir(mode=0o700)
    receipt = root / "receipt"
    with receipt.open("x", encoding="ascii") as fp:
        json.dump(snapshot(root), fp)


def bind_directory(root: Path, name: str) -> None:
    # 只允许追加新目录，已绑定目录和锁不得更换。
    path = root / "receipt"
    require(regular(path, 1), "凭据链接")
    before = json.loads(path.read_bytes())
    current = snapshot(root)
    if before == current:
        return
    require(name not in before["ids"] and name in current["ids"], "目录替换")
    before["ids"][name] = current["ids"][name]
    require(before == current, "目录身份变化")
    with path.open("w", encoding="ascii") as fp:
        json.dump(current, fp)


def register(root: Path, name: str, path: Path) -> None:
    guard = root / "proof" / name.replace("/", "_")
    if guard.exists():
        require(
            regular(path, 2) and regular(guard, 2) and guard.samefile(path),
            "登记文件变化",
        )
        return
    require(regular(path, 1), "异常暂存链接")
    try:
        os.link(path, guard)
    except OSError:
        # 不支持硬链接时继续正常计算，但中断后必须拒绝删除无凭据文件。
        return


def record_links(root: Path) -> None:
    receipt = root / "receipt"
    require(regular(receipt, 1), "凭据链接")
    before = json.loads(receipt.read_bytes())
    current = snapshot(root)
    require(before["guards"].items() <= current["guards"].items(), "登记链接被替换")
    before["guards"] = current["guards"]
    require(before == current, "登记目录变化")
    with receipt.open("w", encoding="ascii") as fp:
        json.dump(current, fp)


def mark(root: Path):
    if (root / "input").exists():
        bind_directory(root, "input")
    for name, path in owned(root).items():
        register(root, name, path)
    record_links(root)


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
        receipt = root / "receipt"
        require(regular(receipt, 1) and receipt.stat().st_size <= 65536, "登记凭据无效")
        sealed = json.loads(receipt.read_bytes())
        require(sealed == snapshot(root), "目录、凭据或锁变化，可能已经提交")
        files = owned(root)
        dirs = [root / "result", root / "proof"]
        if (root / "input").exists():
            dirs.append(root / "input")
        publish = root / "publish"
        if publish.exists():
            dirs.append(publish)
            for key, final in (("rows", "predictions.json"), ("trace", "trace.json")):
                paths = [publish / n for n in (key, final) if (publish / n).exists()]
                require(len(paths) <= 1, "发布别名冲突")
                if paths:
                    files["publish/" + key] = paths[0]
        expected = {receipt, root / "owner", root / "worker", *dirs, *files.values()}
        pairs = []
        for name, path in files.items():
            guard = root / "proof" / name.replace("/", "_")
            require(
                guard.exists()
                and regular(path, 2)
                and regular(guard, 2)
                and guard.samefile(path),
                "所有权不符",
            )
            expected.add(guard)
            pairs.append((path, guard))
        require(
            {p for folder in [root, *dirs] for p in folder.iterdir()} == expected,
            "含未登记文件",
        )
        for path, guard in pairs:
            require(
                snapshot(root) == sealed
                and regular(path, 2)
                and regular(guard, 2)
                and guard.samefile(path),
                "文件已替换",
            )
            path.unlink()
            guard.unlink()
            del sealed["guards"][guard.name]
        require(snapshot(root) == sealed, "目录已替换")
        for folder in dirs:
            folder.rmdir()
        receipt.unlink()
    for role in ("owner", "worker"):
        require(
            regular(root / role, 1) and identity(root / role) == sealed["ids"][role],
            "锁已更换",
        )
        (root / role).unlink()
    root.rmdir()


def guarded_worker(target, root, model, stage, restricted, gate):
    with lease(stage.parent, "worker"):
        target(root, model, stage, restricted, gate)
