"""从独立工作目录调用内部目录包，核验真实 CLI 输出文件。"""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.blind_demo import bind, make


def smoke(command: list[str], output: Path) -> None:
    with TemporaryDirectory() as td:
        base = Path(td) / "合成测试"
        manifest = make(base)
        inbox = base / "inbox"
        results = base / "results"

        def invoke(*args: str | Path) -> None:
            subprocess.run(
                [*command, *map(str, args), "--out", str(results)],
                cwd=td,
                check=True,
                timeout=180,
            )

        invoke("--review", manifest)
        invoke("--blind-tasks", manifest)
        bind(inbox, next(results.glob("blind-*/tasks.json")))
        answers = manifest.parent.rename(base / "closed")
        if sys.platform == "win32":
            refused = subprocess.run(
                [
                    *command,
                    "--predict",
                    str(inbox),
                    "--restrict-files",
                    "--out",
                    str(results),
                ],
                cwd=td,
                timeout=30,
            )
            if refused.returncode != 2 or any(results.glob("predict-*")):
                raise RuntimeError("必须在预测前拒绝不支持的整进程隔离")
            invoke("--predict", inbox, "--windows-thread-limits")
        else:
            invoke("--predict", inbox)
        answers.rename(manifest.parent)
        invoke("--score", manifest, next(results.glob("predict-*/predictions.json")))
        report = json.loads(
            next(results.glob("score-*/report.json")).read_text(encoding="utf8")
        )
        if report["total"] != dict(
            frames=9,
            located=6,
            rejected=3,
            wrong_area=0,
            wrong_position=0,
            tp=3,
            fp=0,
            fn=3,
        ):
            raise RuntimeError(report["total"])
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2), encoding="utf8")


if __name__ == "__main__":
    smoke([str(Path(sys.argv[1]).resolve())], Path(sys.argv[2]))
