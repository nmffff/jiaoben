import argparse
from datetime import datetime
from pathlib import Path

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
    p.add_argument("--simulate", action="store_true")
    p.add_argument("--analyze", nargs="+", type=Path)
    p.add_argument("--out", type=Path, default=output())
    args = p.parse_args()
    if args.analyze:
        for i, path in enumerate(args.analyze):
            result = analyze(path, args.out / str(i))
            print(i, result["frames"], result["cuts"], result["exported"])
        print(args.out)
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
    raise SystemExit(main())
