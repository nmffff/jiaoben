"""以独立审核的本地计划为信任起点，重新推理单来源地标片段。"""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .dataset import require, validate
from .itinerary import Node, Session, label, visual_rows
from .prediction_job import run_prediction
from .scoring import _unique


def read(path):
    require(path.stat().st_size <= 8 * 1024**2, "审核文件上限")
    return path.read_bytes()


def reviewed_steps(spec: dict, source: dict) -> tuple[list, list, list]:
    fields = {"interval", "node", "zone"}
    multi = spec["schema"] == "verified-landmarks-v2"
    if multi:
        steps = spec["steps"]
        require(isinstance(steps, list) and 2 <= len(steps) <= 256, "多地标数量")
        review = source.get("route_review")
        require(
            isinstance(review, dict)
            and review.get("approved") is True
            and label(review.get("reviewer"))
            and review["reviewer"].casefold() != source["reviewer"].strip().casefold()
            and review.get("steps") == steps,
            "缺少独立路线复核或计划冲突",
        )
    else:
        steps = [{key: spec[key] for key in fields}]
    nodes, zones, times = [], [], []
    frames = {f["ms"]: f["position"] for f in source["frames"]}
    seen = set()
    for step in steps:
        require(isinstance(step, dict) and set(step) == fields, "节点字段")
        node = Node(**step["node"])
        require(
            node.kind == "landmark" and node.landmark not in seen, "节点重复或非地标"
        )
        seen.add(node.landmark)
        require(
            (source["map"], source["floor"]) == (node.area, node.floor), "审核楼层冲突"
        )
        interval = step["interval"]
        require(
            isinstance(interval, list)
            and len(interval) == 2
            and all(type(v) is int for v in interval)
            and 0 <= interval[0] < interval[1] <= interval[0] + 1500
            and (not times or times[-1] < interval[0]),
            "确认时间段或顺序",
        )
        require(
            sorted(t for t in frames if interval[0] <= t <= interval[1]) == interval,
            "须精确覆盖两条审核时间",
        )
        zone = step["zone"]
        require(
            isinstance(zone, dict)
            and set(zone) == {"map", "floor", "landmark", "box"}
            and (zone["map"], zone["floor"], zone["landmark"])
            == (node.area, node.floor, node.landmark),
            "地标绑定",
        )
        if multi:
            box = zone["box"]
            require(
                isinstance(box, list)
                and len(box) == 4
                and all(type(v) in (int, float) and 0 <= v <= 1 for v in box),
                "地标区域",
            )
            x, y, r, b = box
            require(
                all(x <= frames[t][0] < r and y <= frames[t][1] < b for t in interval),
                "地标与审核位置不符",
            )
            for other in zones:
                l0, t0, r0, b0 = other["box"]
                require(r <= l0 or r0 <= x or b <= t0 or b0 <= y, "地标区域重叠")
        nodes.append(node)
        zones.append(zone)
        times.extend(interval)
    return nodes, zones, times


def verified(
    plan: Path,
    manifest: Path,
    inbox: Path,
    *,
    timeout=1800,
    cancel=None,
    restricted=False,
    approval=None,
):
    original = read(plan)
    fingerprint = None
    if approval is not None:
        from .plan_signature import authenticate

        fingerprint = authenticate(original, *approval)
    spec = json.loads(original, object_pairs_hook=_unique)
    base = {"schema", "source_id", "media_sha256", "manifest_sha256", "assets_sha256"}
    require(
        isinstance(spec, dict)
        and (
            (
                spec.get("schema") == "verified-landmark-v1"
                and set(spec) == base | {"interval", "node", "zone"}
            )
            or (
                spec.get("schema") == "verified-landmarks-v2"
                and set(spec) == base | {"steps"}
            )
        ),
        "核验计划",
    )
    require(
        approval is None or spec["schema"] == "verified-landmarks-v2", "签名版本不符"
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
    nodes, zones, times = reviewed_steps(spec, source)
    session = Session(nodes)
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
        and len(rows) == len(trace["frames"]) == len(tasks),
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
        nodes=[step["node"] for step in spec["steps"]]
        if "steps" in spec
        else [spec["node"]],
        zones=zones,
        observations=events,
    )
    for i, row in enumerate(visual_rows(visual)):
        if session.state != "running" or session.index != i // 2:
            break
        session.observe(**row)
    if "steps" in spec:
        with (inbox / (source["media_sha256"] + ".video")).open("rb") as fp:
            require(
                hashlib.file_digest(fp, "sha256").hexdigest() == source["media_sha256"],
                "预测媒体变化",
            )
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
    return dict(result, plan=spec, observations=events, signer_fingerprint=fingerprint)
