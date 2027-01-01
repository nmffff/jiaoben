"""仅对已冻结的外部预测评分，预测端不接触导入的真值。"""

import hashlib
import json
from collections import Counter
from math import dist
from pathlib import Path

from .dataset import require
from .review import import_split

RADIUS = 0.02


def _unique(items: list) -> dict:
    result = dict(items)
    require(len(result) == len(items), "重复字段")
    return result


def _point(p: object) -> bool:
    return (
        isinstance(p, list)
        and len(p) == 2
        and all(type(x) in (float, int) and 0 <= x <= 1 for x in p)
    )


def _targets(points: object) -> None:
    require(
        isinstance(points, list) and len(points) <= 256 and all(map(_point, points)),
        "目标坐标或数量",
    )
    require(len(set(map(tuple, points))) == len(points), "重复目标")


def matches(truth: list, predicted: list) -> int:
    """增广路径最大一对一匹配，避免最近邻贪心抢占唯一可用真值。"""
    edges = [
        [j for j, q in enumerate(truth) if dist(p, q) <= RADIUS] for p in predicted
    ]
    owners = {}

    def assign(i: int, seen: set) -> bool:
        for j in edges[i]:
            if j in seen:
                continue
            seen.add(j)
            if j not in owners or assign(owners[j], seen):
                owners[j] = i
                return True
        return False

    return sum(assign(i, set()) for i in range(len(edges)))


def score(manifest: Path, predictions: Path) -> dict:
    raw = predictions.read_bytes()
    rows = json.loads(raw.decode("utf8"), object_pairs_hook=_unique)
    require(isinstance(rows, list) and bool(rows), "预测为空")
    pending = {}
    for row in rows:
        require(
            isinstance(row, dict)
            and set(row) == {"source_id", "media_sha256", "ms", "pose", "chests"},
            "预测字段",
        )
        require(
            all(isinstance(row[k], str) for k in ("source_id", "media_sha256"))
            and type(row["ms"]) is int,
            "预测索引",
        )
        key = (row["source_id"], row["media_sha256"], row["ms"])
        require(key not in pending, "重复预测")
        pending[key] = row
    content = manifest.read_bytes()
    data = json.loads(content.decode("utf8"), object_pairs_hook=_unique)
    groups = {}
    total = Counter(
        frames=0,
        located=0,
        rejected=0,
        wrong_area=0,
        wrong_position=0,
        tp=0,
        fp=0,
        fn=0,
    )
    areas = {}
    for area, label, _ in import_split(
        manifest.parent, data, "holdout", include_source=True
    ):
        source, digest = label["source_id"], label["media_sha256"]
        require(areas.setdefault(digest, area) == area, "同一媒体楼层冲突")
        row = pending.pop((source, digest, label["ms"]), None)
        require(row is not None, "缺失留出预测")
        pose = row["pose"]
        outcome = "rejected"
        if pose is not None:
            require(
                isinstance(pose, dict)
                and set(pose) == {"map", "floor", "position"}
                and all(
                    isinstance(pose[k], str) and pose[k].strip()
                    for k in ("map", "floor")
                )
                and _point(pose["position"]),
                "定位字段",
            )
            if (pose["map"], pose["floor"]) != area:
                outcome = "wrong_area"
            elif dist(pose["position"], label["position"]) > RADIUS:
                outcome = "wrong_position"
            else:
                outcome = "located"
        truth, hits = label["chests"], row["chests"]
        _targets(truth)
        _targets(hits)
        tp = matches(truth, hits)
        counts = Counter(frames=1, tp=tp, fp=len(hits) - tp, fn=len(truth) - tp)
        counts[outcome] += 1
        groups.setdefault(source, Counter(dict.fromkeys(total, 0))).update(counts)
        total.update(counts)
    require(total["frames"] and not pending, "非留出或多余预测")
    return dict(
        mode="external_predictions",
        radius=RADIUS,
        manifest_sha256=hashlib.sha256(content).hexdigest(),
        predictions_sha256=hashlib.sha256(raw).hexdigest(),
        total=total,
        sources=groups,
        metrics=dict(
            total=metrics(total), sources={key: metrics(c) for key, c in groups.items()}
        ),
    )


def blind_tasks(manifest: Path) -> list[dict]:
    """审核端只投影对齐键，耗尽导入器并通过完整性检查后才允许写出。"""
    data = json.loads(manifest.read_text(encoding="utf8"), object_pairs_hook=_unique)
    tasks = []
    areas = {}
    for area, label, _ in import_split(
        manifest.parent, data, "holdout", include_source=True
    ):
        digest = label["media_sha256"]
        require(areas.setdefault(digest, area) == area, "同一媒体楼层冲突")
        _targets(label["chests"])
        tasks.append({key: label[key] for key in ("source_id", "media_sha256", "ms")})
    require(bool(tasks), "留出任务为空")
    return sorted(
        tasks, key=lambda row: (row["source_id"], row["media_sha256"], row["ms"])
    )


def metrics(c: Counter) -> dict[str, float | None]:
    """按原始计数计算比率，分母为空时保留缺失值。"""

    def ratio(n: int, d: int) -> float | None:
        return n / d if d else None

    accepted = c["frames"] - c["rejected"]
    errors = c["wrong_area"] + c["wrong_position"]
    tp, fp, fn = c["tp"], c["fp"], c["fn"]
    return dict(
        coverage=ratio(accepted, c["frames"]),
        false_accept_rate=ratio(errors, c["frames"]),
        error_among_accepted=ratio(errors, accepted),
        precision=ratio(tp, tp + fp),
        recall=ratio(tp, tp + fn),
        f1=ratio(2 * tp, 2 * tp + fp + fn),
    )
