"""只消费离线观测。跨层须有明确传送节点、加载和落点参照物。"""

import json
import math
from dataclasses import dataclass
from pathlib import Path

from .dataset import require
from .scoring import _unique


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


def replay(path: Path) -> dict:
    require(path.stat().st_size <= 8 * 1024**2, "观测文件过大")
    data = json.loads(path.read_bytes(), object_pairs_hook=_unique)
    require(
        set(data) == {"schema", "nodes", "observations"}
        and data["schema"] == "synthetic-itinerary-v1",
        "仅接受模拟观测格式",
    )
    require(
        isinstance(data["observations"], list) and len(data["observations"]) <= 50000,
        "观测上限",
    )
    session = Session([Node(**item) for item in data["nodes"]])
    for row in data["observations"]:
        require(session.state == "running", "终态后仍有观测")
        session.observe(**row)
    result = session.report()
    if result["state"] == "running":
        result["state"] = "incomplete"
    return result
