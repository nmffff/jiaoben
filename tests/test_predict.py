import hashlib
import json
import sys

from main import main
from scripts.blind_demo import bind, make


def test_isolated_prediction(tmp_path, monkeypatch):
    manifest = make(tmp_path)
    inbox = tmp_path / "inbox"

    def call(*args, code=0):
        monkeypatch.setattr(
            sys, "argv", ["main", *map(str, args), "--out", str(tmp_path)]
        )
        assert main() == code

    call("--review", manifest)
    call("--blind-tasks", manifest)
    bind(inbox, next(tmp_path.glob("blind-*/tasks.json")))
    hidden = manifest.parent.rename(tmp_path / "unavailable")
    call("--predict", inbox)
    hidden.rename(manifest.parent)
    pred = next(tmp_path.glob("predict-*/predictions.json"))
    call("--score", manifest, pred)
    report = json.loads(next(tmp_path.glob("score-*/report.json")).read_text())
    assert report["total"] == dict(
        frames=9,
        located=6,
        rejected=3,
        wrong_area=0,
        wrong_position=0,
        tp=3,
        fp=0,
        fn=3,
    )
    assert report["sources"]["s3"]["rejected"] == 3
    trace = json.loads(pred.with_name("trace.json").read_text())
    assert trace["frames"][0]["pose_score"] >= 0.55
    assert trace["frames"][-1]["status"] == "unresolved"
    extra = inbox / "manifest.json"
    extra.write_text("{}")
    call("--predict", inbox, code=2)
    extra.unlink()
    spec = inbox / "assets.json"
    tasks = inbox / "tasks.json"
    rows = json.loads(tasks.read_text())
    config = json.loads(spec.read_text())
    first = inbox / (rows[0]["media_sha256"] + ".video")
    original = first.read_bytes()
    first.write_bytes(b"corrupt")
    call("--predict", inbox, code=2)
    first.write_bytes(original)
    for bad in (
        [dict(rows[0], position=[0, 0])],
        [rows[0], rows[0]],
        [dict(rows[0], ms=77), *rows[1:]],
    ):
        tasks.write_text(json.dumps(bad), encoding="utf8")
        config["tasks_sha256"] = hashlib.sha256(tasks.read_bytes()).hexdigest()
        spec.write_text(json.dumps(config))
        call("--predict", inbox, code=2)
    assert list(tmp_path.glob("predict-*/predictions.json")) == [pred]
