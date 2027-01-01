import json
from dataclasses import dataclass, field
from heapq import heappop, heappush
from pathlib import Path
from random import Random
from typing import Callable, Protocol

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
Point = tuple[int, int]
DIR = ((1, 0), (0, 1), (-1, 0), (0, -1))
# 每格中心为地形/宝箱，左上角独立编码角色，避免遮住交互反馈。
COLORS = np.array(
    [(40, 32, 24), (115, 95, 83), (45, 177, 248), (140, 200, 48)], dtype=np.int32
)
MARK = (236, 226, 52)


@dataclass
class Route:
    size: Point
    start: Point
    walls: set[Point]
    targets: list[Point]

    def __post_init__(self):
        if len(self.size) != 2 or not all(
            type(n) is int and 1 <= n <= 100 for n in self.size
        ):
            raise ValueError("地图尺寸无效")
        for p in [self.start, *self.walls, *self.targets]:
            if len(p) != 2 or not all(
                type(x) is int and 0 <= x < n for x, n in zip(p, self.size, strict=True)
            ):
                raise ValueError("坐标越界")
        if (
            not self.targets
            or len(set(self.targets)) != len(self.targets)
            or self.walls.intersection([self.start, *self.targets])
        ):
            raise ValueError("目标为空、重复或与墙重叠")

    @classmethod
    def load(cls, path: Path):
        d = json.loads(path.read_text(encoding="utf8"))
        if d["version"] != 1:
            raise ValueError("路线版本不兼容")
        return cls(
            tuple(d["size"]),
            tuple(d["start"]),
            set(map(tuple, d["walls"])),
            list(map(tuple, d["targets"])),
        )

    def export(self, path: Path):
        path.write_text(
            json.dumps(
                dict(
                    version=1,
                    size=self.size,
                    start=self.start,
                    walls=sorted(self.walls),
                    targets=self.targets,
                )
            ),
            encoding="utf8",
        )


def neighbors(p: Point, size: Point, walls: set[Point]):
    for dx, dy in DIR:
        q = p[0] + dx, p[1] + dy
        if 0 <= q[0] < size[0] and 0 <= q[1] < size[1] and q not in walls:
            yield q


def plan(p: Point, goal: Point, size: Point, walls: set[Point]) -> list[Point]:
    queue = [(0, p)]
    cost = {p: 0}
    parent = {}
    while queue:
        _, u = heappop(queue)
        if u == goal:
            path = [u]
            while u != p:
                u = parent[u]
                path.append(u)
            return path[::-1]
        for v in neighbors(u, size, walls):
            g = cost[u] + 1
            if g < cost.get(v, float("inf")):
                parent[v] = u
                cost[v] = g
                heappush(queue, (g + abs(v[0] - goal[0]) + abs(v[1] - goal[1]), v))
    return []


@dataclass
class View:
    pos: Point
    walls: set[Point]
    closed: set[Point]
    opened: set[Point]
    confidence: float


def observe(frame: np.ndarray | None, size: Point) -> View | None:
    if frame is None:
        return None
    w, h = size
    img = cv2.resize(frame, (w * 40, h * 40), interpolation=cv2.INTER_AREA).astype(
        np.int32
    )
    dist = np.linalg.norm(img[20::40, 20::40, None] - COLORS, axis=-1)
    markers = np.linalg.norm(img[8::40, 8::40] - MARK, axis=-1)
    ys, xs = np.where(markers < 60)
    if len(xs) != 1:
        return None
    x, y = int(xs[0]), int(ys[0])
    error = max(dist.min(2).max(), markers[y, x])
    if error > 55:
        return None
    labels = dist.argmin(2)
    if labels[y, x] == 1:
        return None
    return View(
        (x, y),
        *({(int(i), int(j)) for j, i in np.argwhere(labels == k)} for k in (1, 2, 3)),
        round(float(1 - error / 255), 3),
    )


class Port(Protocol):
    event: str
    delivered_open: Point | None

    def cancel(self) -> None: ...
    def advance(self) -> str: ...
    def frame(self) -> np.ndarray | None: ...
    def act(self, kind: str, point: Point) -> None: ...


class World:
    def __init__(self, r: Route, seed: int = 42, drift: float = 0):
        self.r = r
        self.pos = r.start
        self.closed = set(r.targets)
        self.opened = set()
        self.walls = r.walls.copy()
        self.rng = Random(seed)
        self.drift = drift
        self.fault = ""
        self.heading = 0
        self.events = {}
        self.delivered_open: Point | None = None
        self.tick_index = 0
        self.event = ""
        self.stride = 1
        self.latency = 0
        self.queued = None

    def configure(self, cfg: dict) -> None:
        self.stride = cfg.get("frame_stride", 1)
        self.latency = cfg.get("latency_ticks", 0)
        self.events = cfg.get("events", {})
        if (
            type(self.stride) is not int
            or not 1 <= self.stride <= 100
            or type(self.latency) is not int
            or not 0 <= self.latency <= 100
        ):
            raise ValueError("帧间隔或延迟无效")
        if not isinstance(self.events, dict) or any(
            not i.isdecimal()
            or str(int(i)) != i
            or int(i) >= cfg["max_steps"]
            or event
            not in ("noise", "fall", "battle", "mask", "lost", "stuck", "ambiguous")
            for i, event in self.events.items()
        ):
            raise ValueError("异常注入配置无效")

    def cancel(self) -> None:
        self.queued = None

    def advance(self) -> str:
        # 每个模拟时钟推进一次。失去观察或场景突变时撤销未交付的动作。
        self.delivered_open = None
        i = self.tick_index
        self.tick_index += 1
        self.event = self.events.get(str(i), "")
        if self.event == "fall":
            self.pos = self.r.start
        if self.event in ("fall", "battle", "lost", "mask", "ambiguous", "stuck"):
            self.cancel()
        if self.queued:
            due, kind, point = self.queued
            if i < due:
                return "等待操作反馈"
            self.queued = None
            self.apply(kind, point)
        if self.event == "battle":
            return "战斗暂停"
        if i % self.stride and not self.event:
            return "等待新画面"
        return ""

    def frame(self) -> np.ndarray | None:
        if "lost" in (self.fault, self.event):
            return None
        w, h = self.r.size
        img = np.zeros((40 * h, 40 * w, 3), np.uint8)
        for j in range(h):
            for i in range(w):
                p = i, j
                k = (
                    1
                    if p in self.walls
                    else 2
                    if p in self.closed
                    else 3
                    if p in self.opened
                    else 0
                )
                x, y = i * 40, j * 40
                img[y + 1 : y + 39, x + 1 : x + 39] = COLORS[k]
        marker = self.pos
        if self.event == "noise":
            choices = list(neighbors(self.pos, self.r.size, self.walls))
            if choices:
                marker = self.rng.choice(choices)
        x, y = (40 * v + 8 for v in marker)
        dx, dy = DIR[self.heading]
        cv2.arrowedLine(
            img,
            (x + 20, y + 20),
            (x + 20 + dx * 8, y + 20 + dy * 8),
            (240, 240, 240),
            2,
        ) if self.pos not in self.closed | self.opened else None
        cv2.circle(img, (x, y), 7, MARK, -1)
        if "mask" in (self.fault, self.event):
            img[:] = 0
        if "ambiguous" in (self.fault, self.event):
            cv2.circle(img, ((x + 40) % img.shape[1], y), 7, MARK, -1)
        return img

    def act(self, kind: str, point: Point) -> None:
        if self.event == "stuck":
            return
        if self.latency:
            self.queued = (self.tick_index - 1 + self.latency, kind, point)
        else:
            self.apply(kind, point)

    def apply(self, kind: str, point: Point):
        if self.fault == "stuck":
            return
        if kind == "open" and self.pos == point and point in self.closed:
            self.delivered_open = point
            self.closed.remove(point)
            self.opened.add(point)
        if kind == "move":
            options = list(neighbors(self.pos, self.r.size, self.walls))
            if point in options:
                if self.rng.random() < self.drift:
                    point = self.rng.choice(options)
                self.heading = DIR.index(
                    (point[0] - self.pos[0], point[1] - self.pos[1])
                )
                self.pos = point


@dataclass
class Agent:
    route: Route
    port: Port
    config: dict
    state: str = "running"
    actions: list = field(default_factory=list)
    results: list = field(default_factory=list)
    retries: int = 0
    last: Point | None = None
    pending: bool = False
    image: np.ndarray | None = None
    guard: Callable | None = None

    def stop(self, reason: str = "stopped"):
        self.port.cancel()
        self.state = reason

    def tick(self, *, observation_status: str = "active"):
        if self.state != "running":
            return
        if len(self.actions) >= self.config["max_steps"]:
            self.stop("timeout")
            return
        # 调整回放间隔不能让已经发生的动作倒退。
        now = (
            self.actions[-1]["time_ms"] + self.actions[-1]["duration_ms"]
            if self.actions
            else 0
        )
        # 在延迟队列推进前撤销，避免同一时刻的失焦与动作交付竞态。
        if observation_status != "active":
            self.stop("safety_stop")
            self.pending = False
            self.image = None
            self.actions.append(
                dict(
                    time_ms=now,
                    duration_ms=0,
                    event=observation_status,
                    kind="wait",
                    point=None,
                    target=self.route.targets[len(self.results)],
                    reason="观察状态不安全，取消待执行动作",
                    state=self.state,
                    position=None,
                    confidence=0,
                )
            )
            return
        wait = self.port.advance()
        # 只有真正交付的交互才等待画面确认，排队或撤销均不计功。
        if self.port.delivered_open == self.route.targets[len(self.results)]:
            self.pending = True
        v = None
        if not wait:
            self.image = self.port.frame()
            v = observe(self.image, self.route.size)
            if self.guard:
                try:
                    status = self.guard(now, v, self.image)
                except Exception:
                    self.stop("audit_failed")
                    raise
                if status != "located":
                    self.port.cancel()
                    if status == "confirm":
                        wait = "等待重定位复核"
                    elif status != "relocalize":
                        self.stop("safety_stop")
                        wait = "安全停止，检查恢复日志"
                    elif v is not None:
                        wait = "等待重定位"
        goal = self.route.targets[len(self.results)]
        kind, point, reason = "wait", goal, "定位失败"
        outcome = None
        if wait:
            reason = wait
        elif v is None:
            self.retries += 1
            if self.retries > self.config["max_retries"]:
                self.stop("lost")
        elif goal in v.opened:
            # 只有交互后的画面包含开启标志，才算本次收集。
            outcome = "collected" if self.pending else "already_open"
        elif goal not in v.closed:
            outcome = "missing"
        else:
            self.retries = self.retries + 1 if self.last == v.pos else 0
            self.last = v.pos
            path = plan(v.pos, goal, self.route.size, v.walls)
            if self.retries > self.config["max_retries"]:
                outcome = "stuck"
            elif not path:
                outcome = "unreachable"
            elif len(path) == 1:
                kind, reason = "open", "已到达，等待下一帧确认"
            else:
                kind, point, reason = "move", path[1], "按当前观察重新规划"
        if outcome:
            self.results.append(dict(target=goal, result=outcome))
            kind, reason = "record", outcome
            self.last = None
            self.retries = 0
            self.pending = False
            if len(self.results) == len(self.route.targets):
                self.stop("finished")
        ms = self.config["interval_ms"]
        self.actions.append(
            dict(
                time_ms=now,
                duration_ms=ms,
                event=self.port.event,
                kind=kind,
                point=point,
                target=goal,
                reason=reason,
                state=self.state,
                position=v.pos if v else None,
                confidence=v.confidence if v else 0,
            )
        )
        if kind in ("move", "open"):
            self.port.act(kind, point)
            if kind == "open" and self.port.delivered_open == point:
                self.pending = True

    def save(self, folder: Path):
        folder.mkdir(parents=True, exist_ok=True)
        data = dict(state=self.state, results=self.results, actions=self.actions)
        (folder / "report.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8"
        )
        if self.image is not None:
            (folder / "last.png").write_bytes(
                cv2.imencode(".png", self.image)[1].tobytes()
            )


def create(
    route: Path = ROOT / "routes/demo.json", config: Path = ROOT / "config/default.json"
) -> Agent:
    r = Route.load(route)
    cfg = json.loads(config.read_text(encoding="utf8"))
    if not (
        1 <= cfg["max_steps"] <= 100000
        and 0 <= cfg["max_retries"] <= 100
        and 0 <= cfg["drift"] <= 1
        and 1 <= cfg["interval_ms"] <= 10000
    ):
        raise ValueError("参数越界")
    world = World(r, cfg["seed"], cfg["drift"])
    world.configure(cfg)
    return Agent(r, world, cfg)
