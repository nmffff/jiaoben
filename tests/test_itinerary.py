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


def visual_fixture():
    d = json.loads((ROOT / "routes/itinerary.json").read_bytes())
    d.update(
        schema="visual-itinerary-v1", source_id="demo", media_sha256="a" * 64, zones=[]
    )
    for floor, name, x in [("1", "arch", 0), ("2", "lift", 0), ("2", "bench", 0.5)]:
        d["zones"].append(
            dict(map="demo", floor=floor, landmark=name, box=[x, 0, x + 0.5, 1])
        )
    for i, o in enumerate(d["observations"]):
        key = dict(source_id="demo", media_sha256="a" * 64, ms=o["ms"])
        active = o["state"] == "active"
        pose = (
            dict(
                map="demo",
                floor=o["floor"],
                position=[0.8 if o["landmark"] == "bench" else 0.2, 0.3],
            )
            if active
            else None
        )
        trace = dict(
            **key,
            status="accepted" if active else "unresolved",
            pose_score=o.get("score"),
            anchor=[0.5, 0.5],
            frame_size=[320, 180],
            roi=[0, 0, 320, 180],
            size=[320, 180],
        )
        feedback = {k: o[k] for k in ("target", "outcome") if k in o}
        if o["state"] == "loading":
            feedback = {"state": "loading"}
        d["observations"][i] = dict(
            prediction=dict(**key, pose=pose, chests=[]), trace=trace, feedback=feedback
        )
    return d


def test_visual(tmp_path):
    p = tmp_path / "visual.json"
    data = visual_fixture()
    p.write_text(json.dumps(data))
    r = replay(p)
    assert (
        r["state"] == "finished"
        and r["collected"] == 1
        and r["results"][2] == "already_open"
    )
    assert r["events"][7]["action"] == "relocalize"
    for change in (
        dict(anchor=None),
        dict(ms=2),
        dict(media_sha256="b" * 64),
        dict(status="unknown"),
        dict(anchor=[0.4, 0.4]),
    ):
        d = visual_fixture()
        d["observations"][1]["trace"].update(change)
        p.write_text(json.dumps(d))
        with pytest.raises(ValueError):
            replay(p)
    data["zones"][2]["box"] = [0, 0, 1, 1]
    p.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        replay(p)
    for index in (2, 9):
        d = visual_fixture()
        d["observations"][index]["feedback"] = {}
        d["observations"] = d["observations"][: index + 2]
        p.write_text(json.dumps(d))
        assert replay(p)["state"] == "safety_stop"


def test_clipped_prompt_cannot_confirm_collection(tmp_path):
    """本机可选中文模型。对原创提示截掉第二字右半部分。"""
    import os
    from pathlib import Path

    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    from gva.ocr import read_line

    if not (model := os.getenv("GVA_TEST_TESSDATA")):
        pytest.skip("需显式指定本机中文模型及 Noto CJK 字体")
    for face in ("SansCJK-Regular", "SerifCJK-Bold"):
        font = ImageFont.truetype(f"/usr/share/fonts/opentype/noto/Noto{face}.ttc", 48)
        image = Image.new("L", (136, 84), 20)
        ImageDraw.Draw(image).text((12, 6), "打开", fill=240, font=font)
        reading = read_line(np.asarray(image)[:, :84], Path(model))
        print(face, reading)
        assert not reading.candidate
        data = visual_fixture()
        row = data["observations"][-1]
        row["trace"]["ocr"] = [
            dict(
                ocr_suggestion="",
                ocr_confidence=reading.confidence,
                complete=False,
                text=reading.text,
            )
        ]
        row["feedback"] = {}
        path = tmp_path / "clipped.json"
        path.write_text(json.dumps(data))
        result = replay(path)
        assert result["state"] == "safety_stop" and result["collected"] == 0
        assert result["events"][-1]["reason"] == "invalid_feedback"
