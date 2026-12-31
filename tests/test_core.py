import cv2
import pytest

from gva.core import Route, create, observe, plan


def run(a):
    for _ in range(a.config["max_steps"] + 1):
        if a.state != "running":
            return [r["result"] for r in a.results]
        a.tick()
    pytest.fail("没有安全退出")


def test_shortest():
    assert len(plan((0, 0), (2, 0), (3, 2), {(1, 0)})) == 5
    assert not plan((0, 0), (2, 0), (3, 1), {(1, 0)})


def test_invalid():
    with pytest.raises(ValueError):
        Route((1, 1), (0, 0), set(), [(1, 1)])


@pytest.mark.parametrize(
    "size", [(1920, 1080), (1920, 1200), (2560, 1440), (2560, 1600), (3840, 2160)]
)
def test_scale(size):
    a = create()
    view = observe(cv2.resize(a.port.frame(), size), a.route.size)
    assert (
        view.pos == a.route.start
        and view.closed == set(a.route.targets)
        and view.walls == a.route.walls
    )


@pytest.mark.parametrize("fault", ["lost", "mask", "ambiguous"])
def test_fault(fault):
    a = create()
    a.port.fault = fault
    assert run(a) == [] and a.state == "lost"
    assert {i["kind"] for i in a.actions} == {"wait"}


def test_drift():
    a = create()
    a.port.drift = 0.18
    a.port.fault = "mask"
    a.tick()
    a.port.fault = ""
    a.port.pos = (2, 5)
    a.port.walls.add((2, 3))
    assert run(a) == ["collected"] * 3


def test_skip():
    a = create()
    x, y, z = a.route.targets
    a.port.closed -= {x, y}
    a.port.opened.add(x)
    a.port.walls.update((8, i) for i in range(6))
    assert run(a) == ["already_open", "missing", "unreachable"]


def test_stop():
    a = create()
    a.config["max_steps"] = 1
    a.tick()
    pos = a.port.pos
    a.tick()
    a.tick()
    assert a.state == "timeout" and a.port.pos == pos and len(a.actions) == 1


def test_no_false_success():
    a = create()
    a.port.pos = a.route.targets[0]
    a.port.fault = "stuck"
    assert run(a) == ["stuck"] * 3
    assert not a.port.opened


def test_collision():
    a = create()
    a.port.act("move", (3, 1))
    assert a.port.pos == a.route.start
