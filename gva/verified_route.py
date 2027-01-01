"""以独立审核的本地计划为信任起点，重新推理单来源地标片段。"""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .dataset import require, validate
from .itinerary import Node, Session, visual_rows
from .prediction_job import run_prediction
from .scoring import _unique


def read(path):
    require(path.stat().st_size <= 8 * 1024**2, "审核文件上限")
    return path.read_bytes()


def verified(
    plan: Path,
    manifest: Path,
    inbox: Path,
    *,
    timeout=1800,
    cancel=None,
    restricted=False,
):
    original = read(plan)
    spec = json.loads(original, object_pairs_hook=_unique)
    require(
        set(spec)
        == {
            "schema",
            "source_id",
            "media_sha256",
            "manifest_sha256",
            "assets_sha256",
            "interval",
            "node",
            "zone",
        }
        and spec["schema"] == "verified-landmark-v1",
        "核验计划",
    )
    raw = read(manifest)
    require(hashlib.sha256(raw).hexdigest() == spec["manifest_sha256"], "审核清单变更")
    data = json.loads(raw, object_pairs_hook=_unique)
    validate(manifest.parent, data)
    sources = [s for s in data["sources"] if s["source_id"] == spec["source_id"]]
    require(
        len(sources) == 1
        and sources[0]["split"] == "holdout"
        and sources[0]["media_sha256"] == spec["media_sha256"],
        "留出来源",
    )
    source = sources[0]
    node = Node(**spec["node"])
    session = Session([node])
    require((source["map"], source["floor"]) == (node.area, node.floor), "审核楼层冲突")
    interval = spec["interval"]
    require(
        isinstance(interval, list)
        and len(interval) == 2
        and all(type(v) is int for v in interval)
        and 0 <= interval[0] < interval[1] <= interval[0] + 1500,
        "确认时间段",
    )
    times = sorted(
        f["ms"] for f in source["frames"] if interval[0] <= f["ms"] <= interval[1]
    )
    require(times == interval, "须精确覆盖两条审核时间")
    tasks = [
        dict(source_id=source["source_id"], media_sha256=source["media_sha256"], ms=ms)
        for ms in times
    ]
    assets = read(inbox / "assets.json")
    index = read(inbox / "tasks.json")
    require(
        hashlib.sha256(assets).hexdigest() == spec["assets_sha256"]
        and json.loads(index, object_pairs_hook=_unique) == tasks,
        "参考资产或时间索引变化",
    )
    with TemporaryDirectory() as tmp:
        folder = Path(tmp) / "prediction"
        folder.mkdir()
        run_prediction(inbox, None, folder, timeout, cancel, restricted=restricted)
        rows = json.loads(read(folder / "predictions.json"), object_pairs_hook=_unique)
        trace = json.loads(read(folder / "trace.json"), object_pairs_hook=_unique)
    require(
        trace["assets_sha256"] == spec["assets_sha256"]
        and trace["tasks_sha256"] == hashlib.sha256(index).hexdigest()
        and len(rows) == len(trace["frames"]) == 2,
        "预测凭据",
    )
    events = []
    for key, p, t in zip(tasks, rows, trace["frames"], strict=True):
        require(all(p[k] == v for k, v in key.items()), "时间或来源不一致")
        events.append(dict(prediction=p, trace=t, feedback={}))
    visual = dict(
        schema="visual-itinerary-v1",
        source_id=source["source_id"],
        media_sha256=source["media_sha256"],
        nodes=[spec["node"]],
        zones=[spec["zone"]],
        observations=events,
    )
    for row in list(visual_rows(visual)):
        if session.state == "running":
            session.observe(**row)
    require(
        read(plan) == original
        and read(manifest) == raw
        and read(inbox / "assets.json") == assets
        and read(inbox / "tasks.json") == index,
        "审核输入变化",
    )
    validate(manifest.parent, data)
    require(cancel is None or not cancel.exists(), "已取消")
    result = session.report()
    if result["state"] == "running":
        result["state"] = "incomplete"
    return dict(result, plan=spec, observations=events)
