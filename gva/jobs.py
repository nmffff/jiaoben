"""GUI 视频分析在独立进程中运行。父进程独占最终结果的提交权。"""

import hashlib
import json
from multiprocessing import get_context
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from .video import analyze, download, publish


def digest(path: Path) -> str:
    with path.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def _run(src: str, root: Path, size: tuple[int, int]) -> None:
    try:
        path = download(src, root) if "://" in src else Path(src)
        media = digest(path)
        result = analyze(path, root / "output", size)
        summary = {
            k: result[k]
            for k in ("frames", "cuts", "exported", "diagnostics", "skipped_images")
        }
        if digest(path) != media:
            raise ValueError("视频在分析时发生变化")
        summary["evidence"] = {
            "media": media,
            **{p.name: digest(p) for p in (root / "output").iterdir() if p.is_file()},
        }
    except Exception as exc:
        # 网络错误可能包含敏感链接，只返回类型。保留受控的本地诊断。
        summary = {
            "error": str(exc)
            if isinstance(exc, ValueError) and "://" not in src
            else type(exc).__name__
        }
    (root / "status.json").write_text(json.dumps(summary), encoding="utf8")


def analyze_job(src: str, folder: Path, size: tuple[int, int], cancel: Event) -> dict:
    if cancel.is_set():
        raise InterruptedError("已停止")
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as tmp:
        root = Path(tmp)
        process = get_context("spawn").Process(target=_run, args=(src, root, size))
        process.start()
        try:
            while process.is_alive():
                if cancel.wait(0.05):
                    raise InterruptedError("已停止")
            if cancel.is_set():
                raise InterruptedError("已停止")
            if process.exitcode != 0:
                raise ValueError("视频分析进程异常退出")
            summary = json.loads((root / "status.json").read_text(encoding="utf8"))
            if "error" in summary:
                raise ValueError(summary["error"])
            publish(root / "output", folder)
            return summary
        finally:
            if process.is_alive():
                process.terminate()
                process.join(1)
                if process.is_alive():
                    process.kill()
            process.join()
            process.close()
