import argparse
import json
from datetime import datetime
from pathlib import Path
from tempfile import mkdtemp

import cv2

from gva.core import ROOT, create
from gva.video import analyze


def output() -> Path:
    return (
        Path.home()
        / "GameVisionAgent"
        / "runs"
        / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    )


def main():
    p = argparse.ArgumentParser(description="GameVisionAgent 离线实验室")
    p.add_argument("--route", type=Path, default=ROOT / "routes/demo.json")
    p.add_argument("--config", type=Path, default=ROOT / "config/default.json")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--gui-smoke", action="store_true")
    mode.add_argument("--simulate", action="store_true")
    mode.add_argument("--analyze", nargs="+", type=Path)
    p.add_argument("--out", type=Path, default=output())
    args = p.parse_args()
    if args.gui_smoke:
        from gva.gui import smoke

        return smoke(args.out)
    if args.analyze:
        args.out.mkdir(parents=True, exist_ok=True)
        folder = Path(mkdtemp(prefix="batch-", dir=args.out))
        summary = []
        for i, path in enumerate(args.analyze):
            try:
                result = analyze(path, folder / str(i))
                row = dict(
                    index=i,
                    frames=result["frames"],
                    cuts=result["cuts"],
                    diagnostics=result["diagnostics"],
                    exported=result["exported"],
                )
            except (OSError, ValueError, cv2.error) as e:
                row = dict(index=i, error=type(e).__name__)
                if isinstance(e, ValueError):
                    row["detail"] = str(e)
            summary.append(row)
            print(row)
        (folder / "batch.json").write_text(
            json.dumps(summary, indent=2), encoding="utf8"
        )
        print(folder)
        return int(any("error" in row for row in summary))
    elif args.simulate:
        a = create(args.route, args.config)
        while a.state == "running":
            a.tick()
        a.save(args.out)
        print(a.state, a.results, args.out)
        return int(
            a.state != "finished"
            or any(r["result"] not in ("collected", "already_open") for r in a.results)
        )
    else:
        from gva.gui import launch

        return launch(args.route, args.config, output)


if __name__ == "__main__":
    from multiprocessing import freeze_support

    freeze_support()
    raise SystemExit(main())
