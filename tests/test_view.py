import json

import pytest

from gva.itinerary import replay
from gva.predict import predict
from gva.scoring import blind_tasks, score
from gva.view import View, calibration
from gva.vision import Pose
from scripts.blind_demo import bind, make


def test_wide(tmp_path):
    manifest = make(tmp_path, wide=True)
    tasks = tmp_path / "audit/tasks.json"
    tasks.write_text(json.dumps(blind_tasks(manifest)))
    inbox = tmp_path / "inbox"
    bind(inbox, tasks)
    config = inbox / "assets.json"
    data = json.loads(config.read_text())
    config.write_text(json.dumps(dict(data, views=None)))
    with pytest.raises(ValueError, match="视图配置"):
        predict(inbox)
    data["maps"][0]["plane"] = [[100, 0, 1], [0, 100, -1]]
    config.write_text(json.dumps(data))
    rows, trace = predict(inbox)
    path = tmp_path / "predictions.json"
    path.write_text(json.dumps(rows))
    result = score(manifest, path)
    assert result["total"] == dict(
        frames=9,
        located=6,
        rejected=3,
        wrong_area=0,
        wrong_position=0,
        tp=3,
        fp=0,
        fn=3,
    )
    assert trace["frames"][0]["plane_xy"] == pytest.approx(
        [100 * 140 / 480 + 1, 100 * 122 / 360 - 1], abs=0.5
    )
    assert all(t["plane_xy"] is None for t in trace["frames"][3:])

    route = tmp_path / "visual.json"
    route.write_text(
        json.dumps(
            dict(
                schema="visual-itinerary-v1",
                source_id="s1",
                media_sha256=rows[0]["media_sha256"],
                nodes=[
                    dict(kind="landmark", area="scene-0", floor="1", landmark="entry")
                ],
                zones=[
                    dict(
                        map="scene-0",
                        floor="1",
                        landmark="entry",
                        box=[0.2, 0.25, 0.5, 0.45],
                    )
                ],
                observations=[
                    dict(prediction=rows[i], trace=trace["frames"][i], feedback={})
                    for i in range(2)
                ],
            )
        )
    )
    report = replay(route)
    assert report["confirmed"] == 0 and report["state"] == "incomplete"
    assert [e["reason"] for e in report["events"]] == ["low_score"] * 2


def test_rotated_anchor():
    view = View.parse(
        1920,
        1200,
        {
            "1920x1200": dict(
                roi=[50, 30, 400, 200], size=[200, 100], anchor=[0.75, 0.5]
            )
        },
    )
    assert view.reference(
        Pose(("a", "1"), (100, 100), 90, 1, 1), (200, 200)
    ) == pytest.approx([0.5, 0.25])
    assert view.reference(Pose(("a", "1"), (100, 10), 90, 1, 1), (200, 200)) is None
    with pytest.raises(ValueError):
        calibration([[1, 0, 1], [2, 0, 1]])


@pytest.mark.parametrize(
    "roi", [[0, 0, 1921, 1080], [10, 0, 300, 300], [-1, 1, 320, 224]]
)
def test_bad_view(roi):
    with pytest.raises(ValueError):
        View.parse(
            1920, 1080, {"1920x1080": dict(roi=roi, size=[160, 112], anchor=None)}
        )


def test_series_target_reset(tmp_path):
    manifest = make(tmp_path, series=81732)
    tasks = tmp_path / "approved.json"
    tasks.write_text(json.dumps(blind_tasks(manifest)))
    inbox = tmp_path / "inbox"
    bind(inbox, tasks)
    rows, trace = predict(inbox)
    for row, frame in zip(rows, trace["frames"], strict=True):
        assert frame["roi"] == (80, 64, 160, 112)
        expected = row["source_id"] != "s3" and row["ms"] == 100
        assert frame["temporal_count"] == int(expected)
        if row["ms"] in (200, 400, 600):
            assert row["chests"] == []
