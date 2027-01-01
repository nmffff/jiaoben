"""独立预测进程。只有审核输入全部读完且进程正常退出，父进程才提交结果。"""

import json
import multiprocessing as mp
import shutil
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO

import cv2

from .dataset import require
from .predict import predict
from .staging import (
    PREFIX,
    bind_directory,
    directory,
    guarded_worker,
    lease,
    mark,
    prepare,
    record_links,
    register,
    regular,
)
from .video import reserve

OUTPUT_LIMIT = 32 * 1024**2


def _worker(
    root: Path, model: Path | None, stage: Path, restricted: bool = False, gate=None
) -> None:
    phase = "setup"
    try:
        if gate is not None:
            require(gate.wait(30), "进程边界未就绪")
        cv2.setNumThreads(1)
        if restricted:
            # PyAV 首次打开容器时延迟导入字幕注册模块，先加载可信运行时代码。
            from importlib import import_module

            from .restrict import restrict_files

            import_module("av.subtitles.stream")
            if sys.platform == "win32":
                from .winlimit import isolate

                phase = "Windows ACL"
                root = isolate(root, stage)
            else:
                restrict_files(root, stage)
        phase = "output"
        budget = OUTPUT_LIMIT
        count = 0

        def encode(obj: object) -> bytes:
            return json.dumps(
                obj, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            ).encode()

        def write(fp: BinaryIO, block: bytes) -> None:
            nonlocal budget
            require(len(block) <= budget, "输出超过预算")
            fp.write(block)
            budget -= len(block)

        with (stage / "rows").open("xb") as rows, (stage / "trace").open("xb") as trace:
            write(rows, b"[")
            write(trace, b'{"frames":[')

            def emit(row: dict, detail: dict) -> None:
                nonlocal count
                if count % 64 == 0 and not (restricted and sys.platform == "win32"):
                    reserve(stage, budget)
                sep = b"," if count else b""
                write(rows, sep + encode(row))
                write(trace, sep + encode(detail))
                count += 1
                if count == 1:
                    rows.flush()

            phase = "predict"
            if restricted and sys.platform == "win32":
                _, meta = predict(root, model, emit=emit, _private_snapshot=True)
            else:
                _, meta = predict(root, model, emit=emit)
            require(count > 0 and meta.pop("frames") == [], "流式记录异常")
            write(rows, b"]")
            write(trace, b"]," + encode(meta)[1:])
    except Exception as exc:
        frame = exc.__traceback__
        locations = []
        while frame:
            locations.append(
                f"{Path(frame.tb_frame.f_code.co_filename).name}:{frame.tb_lineno}"
            )
            frame = frame.tb_next
        msg = (
            str(exc)
            if isinstance(exc, ValueError) and str(exc).startswith("数据准入失败")
            else f"预测失败 {phase} "
            + type(exc).__name__
            + f" ({getattr(exc, 'winerror', 0)})"
        )
        msg += " " + " > ".join(locations[-5:])
        (stage / "error").write_text(msg[:256], encoding="utf8")


def registered_copy(src: Path) -> bool:
    proof = src.parent.parent / "proof"
    if not proof.exists():
        return False
    directory(proof)
    guard = proof / ("result_" + src.name)
    return regular(src, 2) and regular(guard, 2) and guard.samefile(src)


def fresh_output(stage: Path, *, journal=False) -> Path:
    # 只复制已核验结果字节，避免把临时限制 SID 的访问规则带入最终目录。
    target = stage.parent / "publish"
    target.mkdir(mode=0o700)
    if journal:
        bind_directory(stage.parent, "publish")
    require({p.name for p in stage.iterdir()} == {"rows", "trace"}, "暂存结果异常")
    remaining = OUTPUT_LIMIT
    for key in ("rows", "trace"):
        src = stage / key
        info = src.lstat()
        require(
            src.is_file()
            and not src.is_symlink()
            and not getattr(info, "st_file_attributes", 0) & 0x400
            and (info.st_nlink == 1 or registered_copy(src))
            and 0 < info.st_size <= remaining,
            "暂存结果类型或大小异常",
        )
        reserve(target, info.st_size)
        with src.open("rb") as source, (target / key).open("xb") as out:
            if journal:
                register(stage.parent, "publish/" + key, target / key)
                record_links(stage.parent)
            shutil.copyfileobj(source, out, 1024 * 1024)
            require(out.tell() == info.st_size, "结果变化")
        remaining -= info.st_size
    return target


def run_prediction(
    root: Path,
    model: Path | None,
    folder: Path,
    timeout: float,
    cancel: Path | None,
    *,
    restricted: bool = False,
    windows_threads: bool = False,
) -> None:
    require(not restricted or sys.platform != "win32", "Windows 整进程文件限制不可用")
    require(
        not windows_threads or (sys.platform == "win32" and not restricted),
        "线程模式不适用",
    )
    restricted = restricted or windows_threads
    require(0 < timeout <= 86400, "预测超时设置")
    require(not restricted or model is None, "文件隔离模式不允许外部 OCR")
    deadline = time.monotonic() + timeout

    def check() -> None:
        require(cancel is None or not cancel.exists(), "预测已取消")
        require(time.monotonic() < deadline, "预测超时")

    check()
    reserve(folder, OUTPUT_LIMIT)
    require(not folder.is_symlink() and not any(folder.iterdir()), "输出目录必须为空")
    with (
        TemporaryDirectory(dir=folder.parent, prefix=PREFIX) as tmp,
        lease(Path(tmp), "owner", True),
    ):
        with lease(Path(tmp), "worker", True):
            pass
        stage = Path(tmp) / "result"
        stage.mkdir(mode=0o700)
        prepare(stage.parent)
        ctx = mp.get_context("spawn")
        gate = ctx.Event() if restricted and sys.platform == "win32" else None
        budget = None
        process = ctx.Process(
            target=guarded_worker, args=(_worker, root, model, stage, restricted, gate)
        )
        process.start()
        try:
            if gate is not None:
                from .winjob import Budget

                budget = Budget(process.sentinel)
                check()
                gate.set()
            next_disk_check = 0.0
            registered = 0
            while process.is_alive():
                if (
                    restricted
                    and sys.platform == "win32"
                    and time.monotonic() >= next_disk_check
                ):
                    reserve(folder, OUTPUT_LIMIT)
                    next_disk_check = time.monotonic() + 0.5
                check()
                # 普通目录逐件登记。Windows 线程模式须等输入副本完成单链接校验。
                if registered < 2 and (stage / "rows").exists():
                    count = 1 + int((stage / "trace").exists())
                    if count > registered and (
                        not windows_threads or (stage / "rows").stat().st_size > 1
                    ):
                        mark(stage.parent)
                        registered = count
                process.join(0.05)
            check()
            require(process.exitcode == 0, "预测进程异常退出")
            if (stage / "error").exists():
                raise ValueError((stage / "error").read_text(encoding="utf8"))
            require(
                all((stage / k).is_file() for k in ("rows", "trace")), "预测结果缺失"
            )
            check()
            # 任意平台均不发布残留文件、链接或额外内容。
            mark(stage.parent)
            stage = fresh_output(stage, journal=True)
            # 同卷目录重命名是唯一提交点，取消或崩溃不会露出单个结果文件。
            (stage / "rows").rename(stage / "predictions.json")
            (stage / "trace").rename(stage / "trace.json")
            folder.rmdir()
            try:
                check()
                stage.rename(folder)
            except BaseException:
                folder.mkdir(exist_ok=True)
                raise
        finally:
            if budget is not None:
                budget.close()
            if process.is_alive():
                process.terminate()
                process.join(0.5)
                if process.is_alive():
                    process.kill()
                    process.join()
            process.close()
