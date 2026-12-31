"""独立预测进程。只有审核输入全部读完且进程正常退出，父进程才提交结果。"""

import json
import multiprocessing as mp
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2

from .dataset import require
from .predict import predict
from .video import reserve

OUTPUT_LIMIT = 32 * 1024**2


def _worker(root: Path, model: Path | None, stage: Path) -> None:
    try:
        cv2.setNumThreads(1)
        rows, trace = predict(root, model)
        budget = OUTPUT_LIMIT
        for name, data in (("trace", trace), ("rows", rows)):
            raw = json.dumps(
                data, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            ).encode()
            require(len(raw) <= budget, "输出超过预算")
            reserve(stage, len(raw))
            (stage / name).write_bytes(raw)
            budget -= len(raw)
    except Exception as exc:
        msg = (
            str(exc)
            if isinstance(exc, ValueError) and str(exc).startswith("数据准入失败")
            else "预测失败 " + type(exc).__name__
        )
        (stage / "error").write_text(msg[:256], encoding="utf8")


def run_prediction(
    root: Path, model: Path | None, folder: Path, timeout: float, cancel: Path | None
) -> None:
    require(0 < timeout <= 86400, "预测超时设置")
    deadline = time.monotonic() + timeout

    def check() -> None:
        require(cancel is None or not cancel.exists(), "预测已取消")
        require(time.monotonic() < deadline, "预测超时")

    check()
    reserve(folder, OUTPUT_LIMIT)
    with TemporaryDirectory(dir=folder) as tmp:
        stage = Path(tmp)
        process = mp.get_context("spawn").Process(
            target=_worker, args=(root, model, stage)
        )
        process.start()
        try:
            while process.is_alive():
                check()
                process.join(0.05)
            check()
            require(process.exitcode == 0, "预测进程异常退出")
            if (stage / "error").exists():
                raise ValueError((stage / "error").read_text(encoding="utf8"))
            require(
                all((stage / k).is_file() for k in ("rows", "trace")), "预测结果缺失"
            )
            check()
            (stage / "trace").replace(folder / "trace.json")
            try:
                check()
                (stage / "rows").replace(folder / "predictions.json")
            except BaseException:
                (folder / "trace.json").unlink(missing_ok=True)
                raise
        finally:
            if process.is_alive():
                process.terminate()
                process.join(0.5)
                if process.is_alive():
                    process.kill()
                    process.join()
            process.close()
