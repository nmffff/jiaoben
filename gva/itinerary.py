"""只消费离线观测。跨层须有明确传送节点、加载和落点参照物。"""

import json
import math
from dataclasses import dataclass
from pathlib import Path

from .dataset import require
from .scoring import _unique
from .view import View


def label(value: object) -> bool:
    return isinstance(value, str) and 0 < len(value) <= 80 and value == value.strip()


@dataclass(frozen=True)
class Node:
    kind: str
    area: str
    floor: str
    landmark: str
    target: str | None = None

    def __post_init__(self):
        require(
            self.kind in ("landmark", "teleport", "chest")
            and all(label(v) for v in (self.area, self.floor, self.landmark)),
            "节点语义",
        )
        require(
            label(self.target) if self.kind == "chest" else self.target is None,
            "目标标识",
        )


class Session:
    def __init__(self, nodes: list[Node]):
        require(1 <= len(nodes) <= 4096 and nodes[0].kind == "landmark", "起始参照物")
        seen = set()
        for i, node in enumerate(nodes):
            if node.target:
                key = (node.area, node.floor, node.target)
                require(key not in seen, "重复目标")
                seen.add(key)
            if i:
                prev = nodes[i - 1]
                changed = (prev.area, prev.floor) != (node.area, node.floor)
                require(not changed or node.kind == "teleport", "未声明跨区")
                if node.kind == "teleport":
                    require(
                        prev.kind == "landmark"
                        and (changed or node.landmark != prev.landmark),
                        "传送来源或落点不明",
                    )
        self.nodes = tuple(nodes)
        self.index = self.retries = self.streak = 0
        self.last = -1
        self.state = "running"
        self.loaded = False
        self.events = []
        self.results = {}
        self.pending = None

    def observe(
        self,
        ms: int,
        state: str,
        *,
        area=None,
        floor=None,
        landmark=None,
        score=0,
        target=None,
        outcome=None,
    ) -> str:
        if self.state != "running":
            return self.state
        node = self.nodes[self.index]
        prior = self.index
        action = "stop"
        reason = "unknown"
        if (
            type(ms) is not int
            or ms <= self.last
            or ms < 0
            or len(self.events) >= 50000
        ):
            reason = "clock_or_budget"
        elif state in ("lost", "occluded", "loading"):
            self.streak = 0
            self.pending = None
            self.retries += 1
            if state == "loading" and node.kind == "teleport":
                self.loaded = True
            if self.retries <= 3 and (state != "loading" or node.kind == "teleport"):
                action = "relocalize"
                reason = state
            else:
                reason = "unexpected_loading_or_retry_limit"
        elif state == "active":
            if (area, floor, landmark) != (node.area, node.floor, node.landmark):
                reason = "reference_conflict"
            elif (
                type(score) not in (float, int)
                or not math.isfinite(score)
                or not 0 <= score <= 1
            ):
                reason = "invalid_score"
            elif node.kind == "teleport" and not self.loaded:
                reason = "missing_transition"
            elif target != node.target or (
                outcome not in ("collected", "already_open")
                if node.kind == "chest"
                else outcome is not None
            ):
                reason = "invalid_feedback"
            elif score < 0.9:
                self.streak = 0
                self.pending = None
                self.retries += 1
                reason = "low_score"
                if self.retries <= 3:
                    action = "relocalize"
            elif self.streak and outcome != self.pending:
                reason = "feedback_conflict"
            elif not self.streak:
                self.streak = 1
                self.pending = outcome
                action = "confirm_again"
                reason = node.kind
            elif ms - self.last > 1500:
                reason = "stale_confirmation"
            else:
                if node.kind == "chest":
                    self.results[self.index] = outcome
                self.index += 1
                self.streak = self.retries = 0
                self.loaded = False
                self.pending = None
                action = "checkpoint"
                reason = node.kind
                if self.index == len(self.nodes):
                    self.state = "finished"
        if action == "stop":
            self.state = "safety_stop"
        if type(ms) is int:
            self.last = ms
        self.events.append(
            dict(
                ms=self.last,
                node=prior,
                action=action,
                reason=reason,
                confirmed=self.index,
            )
        )
        return action

    def report(self) -> dict:
        return dict(
            simulation_only=True,
            state=self.state,
            confirmed=self.index,
            events=self.events,
            results=self.results,
            collected=sum(x == "collected" for x in self.results.values()),
        )


def visual_rows(data):
    """仅用归一化参考图坐标判断地标。加载与收集由模拟器独立提供。"""
    require(
        set(data)
        == {"schema", "nodes", "observations", "source_id", "media_sha256", "zones"}
        and label(data["source_id"]),
        "视觉路线字段",
    )
    digest = data["media_sha256"]
    require(
        isinstance(digest, str)
        and len(digest) == 64
        and all(c in "0123456789abcdef" for c in digest),
        "媒体摘要",
    )
    zones = data["zones"]
    require(isinstance(zones, list) and 1 <= len(zones) <= 256, "参照区域")
    seen = set()
    for zone in zones:
        require(
            isinstance(zone, dict) and set(zone) == {"map", "floor", "landmark", "box"},
            "区域字段",
        )
        key = tuple(zone[k] for k in ("map", "floor", "landmark"))
        require(all(map(label, key)) and key not in seen, "重复或未知地标")
        seen.add(key)
        box = zone["box"]
        require(
            isinstance(box, list)
            and len(box) == 4
            and all(type(x) in (int, float) for x in box)
            and 0 <= box[0] < box[2] <= 1
            and 0 <= box[1] < box[3] <= 1,
            "区域边界",
        )
    layout = None
    for event in data["observations"]:
        require(
            isinstance(event, dict)
            and set(event) == {"prediction", "trace", "feedback"},
            "观测字段",
        )
        p, t, f = event["prediction"], event["trace"], event["feedback"]
        require(
            isinstance(p, dict)
            and set(p) == {"source_id", "media_sha256", "ms", "pose", "chests"}
            and isinstance(t, dict)
            and isinstance(f, dict),
            "预测格式",
        )
        ms = p["ms"]
        require(
            p["media_sha256"] == t.get("media_sha256") == digest
            and type(ms) is int
            and type(t.get("ms")) is int
            and ms == t["ms"]
            and p["source_id"] == t.get("source_id") == data["source_id"],
            "观测对齐",
        )
        anchor = t.get("anchor")
        require(
            isinstance(anchor, list)
            and len(anchor) == 2
            and all(type(v) in (int, float) and 0 <= v < 1 for v in anchor),
            "缺少角色锚点",
        )
        current = (anchor, t.get("frame_size"), t.get("roi"), t.get("size"))
        frame = current[1]
        require(
            isinstance(frame, list)
            and len(frame) == 2
            and all(type(x) is int and 0 < x <= 16384 for x in frame),
            "帧尺寸",
        )
        View.parse(
            *frame,
            {
                f"{frame[0]}x{frame[1]}": dict(
                    anchor=anchor, roi=current[2], size=current[3]
                )
            },
        )
        require(layout is None or current == layout, "布局变化")
        layout = current
        require(
            "pose_score" in t
            and isinstance(p["chests"], list)
            and len(p["chests"]) <= 256
            and all(
                isinstance(c, list)
                and len(c) == 2
                and all(type(x) in (int, float) and 0 <= x < 1 for x in c)
                for c in p["chests"]
            ),
            "预测证据字段",
        )
        pose = p["pose"]
        score = t.get("pose_score")
        if pose is None:
            require(
                t.get("status") == "unresolved"
                and score is None
                and f in ({}, {"state": "loading"}),
                "丢失时反馈冲突",
            )
            yield dict(ms=ms, state=f.get("state", "lost"))
            continue
        require(
            isinstance(pose, dict)
            and set(pose) == {"map", "floor", "position"}
            and t.get("status") == "accepted"
            and type(score) in (int, float)
            and 0 <= score <= 1,
            "定位证据",
        )
        point = pose["position"]
        require(
            isinstance(point, list)
            and len(point) == 2
            and all(type(x) in (int, float) and 0 <= x < 1 for x in point),
            "参考图位置",
        )
        x, y = point
        hits = [
            z
            for z in zones
            if (pose["map"], pose["floor"]) == (z["map"], z["floor"])
            and z["box"][0] <= x < z["box"][2]
            and z["box"][1] <= y < z["box"][3]
        ]
        require(
            len(hits) == 1
            and (
                not f
                or (
                    set(f) == {"target", "outcome"}
                    and label(f["target"])
                    and f["outcome"] in ("collected", "already_open")
                )
            ),
            "地标或反馈不明确",
        )
        yield dict(
            ms=ms,
            state="active",
            area=pose["map"],
            floor=pose["floor"],
            landmark=hits[0]["landmark"],
            score=score,
            **f,
        )


def replay(path: Path) -> dict:
    require(path.stat().st_size <= 8 * 1024**2, "观测文件过大")
    data = json.loads(path.read_bytes(), object_pairs_hook=_unique)
    visual = isinstance(data, dict) and data.get("schema") == "visual-itinerary-v1"
    require(
        visual
        or set(data) == {"schema", "nodes", "observations"}
        and data["schema"] == "synthetic-itinerary-v1",
        "仅接受模拟观测格式",
    )
    require(
        isinstance(data["observations"], list) and len(data["observations"]) <= 50000,
        "观测上限",
    )
    session = Session([Node(**item) for item in data["nodes"]])
    for row in visual_rows(data) if visual else data["observations"]:
        require(session.state == "running", "终态后仍有观测")
        session.observe(**row)
    result = session.report()
    if result["state"] == "running":
        result["state"] = "incomplete"
    return result
