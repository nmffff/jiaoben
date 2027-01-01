import argparse
import json
import subprocess
import sys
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
    mode.add_argument(
        "--check-playback", type=Path, nargs="+", help="无界面逐帧检查授权本地回放"
    )
    mode.add_argument("--gui-smoke", action="store_true")
    p.add_argument("--capture-pid", type=int, help="授权测试窗口进程 ID")
    mode.add_argument(
        "--verified-itinerary",
        type=Path,
        nargs=3,
        metavar=("PLAN", "MANIFEST", "INBOX"),
        help="重新推理审核片段并按时间核验地标",
    )
    mode.add_argument("--itinerary", type=Path, help="仅模拟多楼层节点与传送反馈复核")
    mode.add_argument(
        "--signed-itinerary",
        type=Path,
        nargs=5,
        metavar=("PLAN", "MANIFEST", "INBOX", "PUBLIC_KEY", "SIGNATURE"),
        help="使用独立可信公钥验签后重算多地标",
    )
    mode.add_argument("--simulate", action="store_true")
    mode.add_argument(
        "--guard-simulation",
        metavar="TITLE",
        help="仅授权窗口状态约束合成模拟，需 --allow-read-only-capture",
    )
    p.add_argument(
        "--allow-read-only-capture", action="store_true", help="明确许可只读窗口采样"
    )
    mode.add_argument(
        "--codec-probe", action="store_true", help="核对 Windows 目录包实际加载的解码库"
    )
    mode.add_argument(
        "--score",
        nargs=2,
        type=Path,
        metavar=("MANIFEST", "PREDICTIONS"),
        help="独立评估本地留出预测",
    )
    mode.add_argument("--blind-tasks", type=Path, help="导出不含真值的留出任务索引")
    mode.add_argument(
        "--recover-prediction", type=Path, help="仅回收指定的本机中断预测暂存目录"
    )
    mode.add_argument("--predict", type=Path, help="从独立目录生成离线预测")
    mode.add_argument("--review", type=Path, help="只读复核本地授权清单与视频")
    mode.add_argument(
        "--evaluate", action="store_true", help="运行独立合成地图留出评估"
    )
    mode.add_argument("--analyze", nargs="+", type=Path)
    mode.add_argument("--ocr-line", type=Path, help="识别已授权单行中文图片")
    p.add_argument("--predict-timeout", type=float, default=1800, help="预测总超时秒数")
    p.add_argument("--cancel-file", type=Path, help="此文件出现即取消预测")
    p.add_argument("--tessdata", type=Path)
    p.add_argument("--out", type=Path, default=output())
    limits = p.add_mutually_exclusive_group()
    limits.add_argument(
        "--windows-thread-limits",
        action="store_true",
        help="仅可信素材的 Windows 显式线程降权，无法限制独立原生线程",
    )
    limits.add_argument(
        "--restrict-files",
        action="store_true",
        help="Linux x86-64 Landlock，Windows 无整进程边界，拒绝启动",
    )
    args = p.parse_args()
    if args.restrict_files and not (
        args.predict or args.verified_itinerary or args.signed_itinerary
    ):
        p.error("--restrict-files 仅用于预测或地标重算")
    if args.restrict_files and sys.platform == "win32":
        p.error("Windows 整进程文件限制不可用，预测未启动")
    if args.windows_thread_limits and (sys.platform != "win32" or not args.predict):
        p.error("--windows-thread-limits 仅限 Windows --predict")
    if args.recover_prediction:
        from gva.staging import recover

        try:
            recover(args.recover_prediction)
            return 0
        except (OSError, ValueError, RecursionError) as exc:
            reason = (
                str(exc) if type(exc) is ValueError else "任务占用、凭据缺失或文件异常"
            )
            print(f"回收拒绝或未完成，保留剩余内容。{reason}", file=sys.stderr)
            return 2
    if args.check_playback:
        from gva.player import check_playback

        try:
            reports = [check_playback(path) for path in args.check_playback]
            args.out.mkdir(exist_ok=True, parents=True)
            with (args.out / "playback.json").open("x", encoding="utf8") as f:
                json.dump(reports, f, indent=2)
            return 0
        except (OSError, ValueError):
            return 2
    if args.itinerary or args.verified_itinerary or args.signed_itinerary:
        from gva.itinerary import replay

        try:
            if args.verified_itinerary or args.signed_itinerary:
                from gva.verified_route import verified

                report = verified(
                    *(args.signed_itinerary or args.verified_itinerary)[:3],
                    approval=args.signed_itinerary[3:]
                    if args.signed_itinerary
                    else None,
                    timeout=args.predict_timeout,
                    cancel=args.cancel_file,
                    restricted=args.restrict_files,
                )
            else:
                report = replay(args.itinerary)
            args.out.mkdir(parents=True, exist_ok=True)
            dest = Path(mkdtemp(prefix="itinerary-", dir=args.out))
            (dest / "report.json").write_text(
                json.dumps(report, indent=2), encoding="utf8"
            )
            print(dest)
            return int(report["state"] != "finished")
        except (OSError, ValueError, TypeError, KeyError):
            return 2
    if args.ocr_line:
        from dataclasses import asdict

        import numpy as np

        from gva.ocr import read_line

        if not args.tessdata:
            p.error("--ocr-line 需要 --tessdata")
        args.out.mkdir(parents=True, exist_ok=True)
        folder = Path(mkdtemp(prefix="ocr-", dir=args.out))
        try:
            from PIL import Image

            with Image.open(args.ocr_line) as source:
                if source.width * source.height > 4096 * 2160:
                    raise ValueError("图片超过预算")
                reading = read_line(np.asarray(source.convert("L")), args.tessdata)
            result = asdict(reading)
            status = 0
        except (OSError, ValueError, subprocess.SubprocessError, cv2.error) as exc:
            result = {"error": type(exc).__name__}
            status = 2
        (folder / "ocr.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8"
        )
        print(folder)
        return status
    if args.codec_probe:
        from gva.codec_runtime import verify

        if sys.platform != "win32" or not getattr(sys, "frozen", False):
            return 2
        from gva.video import sample

        args.out.mkdir(parents=True, exist_ok=True)
        clip = sample(args.out / "sample")
        result = verify(Path(sys.executable).parent, clip)
        (args.out / "codec.json").write_text(
            json.dumps(result, indent=2), encoding="utf8"
        )
        return 0
    if args.gui_smoke:
        from gva.gui import smoke

        return smoke(args.out)
    if args.review or args.evaluate or args.score or args.blind_tasks or args.predict:
        args.out.mkdir(parents=True, exist_ok=True)
        folder = Path(
            mkdtemp(
                prefix="predict-"
                if args.predict
                else "blind-"
                if args.blind_tasks
                else "score-"
                if args.score
                else "review-"
                if args.review
                else "synthetic-",
                dir=args.out,
            )
        )
        try:
            if args.predict:
                from gva.prediction_job import run_prediction

                run_prediction(
                    args.predict,
                    args.tessdata,
                    folder,
                    args.predict_timeout,
                    args.cancel_file,
                    restricted=args.restrict_files,
                    windows_threads=args.windows_thread_limits,
                )
                print(folder)
                return 0
            if args.blind_tasks:
                from gva.scoring import blind_tasks

                tasks = blind_tasks(args.blind_tasks)
                (folder / "tasks.json").write_text(
                    json.dumps(tasks, ensure_ascii=False, indent=2), encoding="utf8"
                )
                print(folder)
                return 0
            if args.score:
                from gva.scoring import score

                report = score(*args.score)
            elif args.review:
                from gva.review import review

                manifest = json.loads(args.review.read_text(encoding="utf8"))
                report = review(args.review.parent, manifest, args.tessdata)
            else:
                from scripts.evaluate_holdout import evaluate

                cv2.setNumThreads(1)
                report = evaluate()
            status = 1 if report.get("needs_review") else 0
        except (OSError, ValueError, subprocess.SubprocessError, cv2.error) as exc:
            report = {"error": type(exc).__name__}
            if isinstance(exc, ValueError) and str(exc).startswith("数据准入失败"):
                report["detail"] = str(exc)
            status = 2
        (folder / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8"
        )
        print(folder)
        return status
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
    elif args.simulate or args.guard_simulation is not None:
        if args.guard_simulation is not None:
            if (
                not args.allow_read_only_capture
                or not args.guard_simulation.strip()
                or not 0 < (args.capture_pid or 0) <= 0xFFFFFFFF
                or not args.cancel_file
            ):
                p.error(
                    "需完整标题、--capture-pid、--allow-read-only-capture 和 --cancel-file"
                )
        from gva.recovery import attach

        a = create(args.route, args.config)
        attach(a, args.out)
        if args.guard_simulation is None:
            while a.state == "running":
                a.tick()
        else:
            from gva.capture import Monitor, guarded_simulation

            try:
                guarded_simulation(
                    a,
                    args.guard_simulation,
                    args.cancel_file.exists,
                    monitor=Monitor(expected_pid=args.capture_pid),
                )
            except KeyboardInterrupt:
                a.stop("cancelled")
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
