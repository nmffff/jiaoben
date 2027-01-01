import json

import pytest

from gva.core import ROOT
from gva.itinerary import replay


def test_demo():
    fixture = ROOT / "routes/itinerary.json"
    a = replay(fixture)
    assert a == replay(fixture)
    assert a["state"] == "finished" and a["confirmed"] == 4
    assert a["results"] == {2: "already_open", 3: "collected"} and a["collected"] == 1


@pytest.mark.parametrize(
    "index,change",
    [
        (2, None),
        (4, dict(floor="1")),
        (1, dict(ms=0)),
        (0, dict(state="combat")),
        (6, dict(outcome="collected")),
        (9, dict(target="A")),
        (9, dict(score=0.7)),
        (9, dict(ms=9000)),
    ],
)
def test_missing_or_conflicting(tmp_path, index, change):
    d = json.loads((ROOT / "routes/itinerary.json").read_bytes())
    items = d["observations"]
    if change is None:
        items.pop(index)
    else:
        items[index].update(change)
    d["observations"] = items[: index + 1]
    f = tmp_path / "fixture"
    f.write_text(json.dumps(d))
    r = replay(f)
    assert r["state"] in ("safety_stop", "incomplete") and r["collected"] == 0


def test_no_inferred_warp(tmp_path):
    d = json.loads((ROOT / "routes/itinerary.json").read_bytes())
    d["nodes"][1]["kind"] = "landmark"
    f = tmp_path / "fixture"
    f.write_text(json.dumps(d))
    with pytest.raises(ValueError, match="跨区"):
        replay(f)
