import hashlib

import numpy as np
import pytest

from gva.dataset import validate
from gva.localize import localize_crop
from scripts.evaluate_scene import evaluate


@pytest.fixture
def manifest(tmp_path):
    rows = []
    for i, split in enumerate(("train", "holdout")):
        row = dict(
            source_id=str(i),
            name="synthetic",
            version="1",
            map="demo",
            floor=str(i),
            url=f"https://example.invalid/{i}",
            permission="synthetic test",
            reviewer="test",
            quality="fixture",
            acquired_utc="2020-01-01T00:00:00Z",
            split=split,
            approved=True,
            purposes=["training", "evaluation"],
            frames=[
                dict(ms=0, reviewed=True, position=[0.1, 0.4], chests=[[0.2, 0.5]])
            ],
        )
        for key in ("media", "evidence"):
            filename = key + str(i)
            data = filename.encode()
            (tmp_path / filename).write_bytes(data)
            row[key] = filename
            row[key + "_sha256"] = hashlib.sha256(data).hexdigest()
        rows.append(row)
    return {"schema": 1, "sources": rows}


def test_admit(tmp_path, manifest):
    assert validate(tmp_path, manifest) == {"train": 1, "holdout": 1}


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("approved", False),
        ("purposes", ["training"]),
        ("floor", "0"),
        ("source_id", "0"),
        ("media_sha256", "bad"),
        ("evidence", "../escape"),
        ("url", "https://example.invalid/0"),
        ("url", "https://example.invalid/a?token=unsafe"),
    ],
)
def test_reject(tmp_path, manifest, key, value):
    manifest["sources"][1][key] = value
    with pytest.raises(ValueError):
        validate(tmp_path, manifest)


def test_bad_truth(tmp_path, manifest):
    manifest["sources"][0]["frames"][0]["position"] = [float("nan"), 1]
    with pytest.raises(ValueError):
        validate(tmp_path, manifest)


def test_repeat():
    patch = np.random.default_rng(0).integers(0, 256, (60, 90), dtype=np.uint8)
    candidate = localize_crop(np.tile(patch, (2, 2)), patch)
    assert not candidate or not candidate.accepted


def test_scene():
    r = evaluate(seed=818, count=12)
    assert r["accepted"] == 12 and r["max_error_px"] == 0
    assert (r["tp"], r["fp"], r["fn"]) == (6, 0, 0)


def test_review_and_import(tmp_path, manifest):
    import cv2

    from gva.review import import_split, review

    for i, r in enumerate(manifest["sources"]):
        p = tmp_path / f"clip{i}.avi"
        writer = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"MJPG"), 10, (160, 96))
        img = np.random.default_rng(i).integers(0, 256, (96, 160, 3), dtype=np.uint8)
        for _ in range(3):
            writer.write(img)
        writer.release()
        r.update(media=p.name, media_sha256=hashlib.sha256(p.read_bytes()).hexdigest())
    assert not review(tmp_path, manifest)["needs_review"]
    samples = list(import_split(tmp_path, manifest, "holdout"))
    assert len(samples) == 1 and samples[0][0] == ("demo", "1")
    labels = manifest["sources"][0]["frames"]
    labels.append(dict(labels[0], ms=100))
    assert review(tmp_path, manifest)["needs_review"]
    with pytest.raises(ValueError, match="质量"):
        list(import_split(tmp_path, manifest, "train"))
    labels[1]["ms"] = 120
    with pytest.raises(ValueError, match="未对齐"):
        review(tmp_path, manifest)


def test_review_cli(tmp_path, monkeypatch, manifest):
    import json
    import sys

    from main import main

    manifest["sources"][0]["approved"] = False
    p = tmp_path / "授权.json"
    p.write_text(json.dumps(manifest), encoding="utf8")
    monkeypatch.setattr(
        sys, "argv", ["main", "--review", str(p), "--out", str(tmp_path)]
    )
    assert main() == 2
    report = json.loads(
        next(tmp_path.glob("review-*/report.json")).read_text(encoding="utf8")
    )
    assert "用途" in report["detail"]
    assert "example.invalid" not in str(report)


def test_independent_score(tmp_path, manifest, monkeypatch):
    import json
    import sys

    import cv2

    from gva.scoring import matches
    from main import main

    assert matches([[0, 0], [0.03, 0]], [[0.015, 0], [0, 0]]) == 2
    for i, r in enumerate(manifest["sources"]):
        path = tmp_path / f"source{i}.avi"
        writer = cv2.VideoWriter(
            str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (160, 96)
        )
        rng = np.random.default_rng(i)
        for _ in range(4):
            writer.write(rng.integers(0, 256, (96, 160, 3), dtype=np.uint8))
        writer.release()
        r.update(
            media=path.name, media_sha256=hashlib.sha256(path.read_bytes()).hexdigest()
        )
    frame = r["frames"][0]
    r["frames"] = [dict(frame, ms=i * 100) for i in range(4)]
    pose = dict(map="demo", floor="1", position=[0.1, 0.4])
    rows = [
        dict(
            source_id="1",
            media_sha256=r["media_sha256"],
            ms=i * 100,
            pose=p,
            chests=[[0.2, 0.5]] if i == 0 else [[0.6, 0.8]],
        )
        for i, p in enumerate(
            (pose, None, dict(pose, floor="2"), dict(pose, position=[0, 0]))
        )
    ]
    m, p = tmp_path / "清单.json", tmp_path / "预测.json"

    def run(records, status=2):
        out = tmp_path / str(len(list(tmp_path.iterdir())))
        m.write_text(json.dumps(manifest), encoding="utf8")
        p.write_text(json.dumps(records), encoding="utf8")
        monkeypatch.setattr(
            sys, "argv", ["main", "--score", str(m), str(p), "--out", str(out)]
        )
        assert main() == status
        report = json.loads(
            next(out.glob("score-*/report.json")).read_text(encoding="utf8")
        )
        assert ("total" in report) == (status == 0)
        return report

    def export(status):
        out = tmp_path / f"blind{status}"
        m.write_text(json.dumps(manifest), encoding="utf8")
        monkeypatch.setattr(
            sys, "argv", ["main", "--blind-tasks", str(m), "--out", str(out)]
        )
        assert main() == status
        return list(out.glob("blind-*/tasks.json"))

    (path,) = export(0)
    tasks = json.loads(path.read_text(encoding="utf8"))
    assert tasks == [
        dict(source_id="1", media_sha256=r["media_sha256"], ms=i * 100)
        for i in range(4)
    ]
    predictions = [
        dict(task, pose=row["pose"], chests=row["chests"])
        for task, row in zip(tasks, rows, strict=True)
    ]
    report = run(predictions[::-1], 0)
    rates = dict(
        coverage=0.75,
        false_accept_rate=0.5,
        error_among_accepted=2 / 3,
        precision=0.25,
        recall=0.25,
        f1=0.25,
    )
    assert report["metrics"] == dict(total=rates, sources={"1": rates})
    assert report["sources"] == {
        "1": dict(
            frames=4,
            located=1,
            rejected=1,
            wrong_area=1,
            wrong_position=1,
            tp=1,
            fp=3,
            fn=3,
        )
    }
    run([])
    run(rows[:-1])
    run(rows + [rows[0]])
    run(
        rows
        + [
            dict(
                rows[0],
                source_id="0",
                media_sha256=manifest["sources"][0]["media_sha256"],
            )
        ]
    )
    run([dict(rows[0], chests=[[0.2, 0.5], [0.2, 0.5]]), *rows[1:]])
    r["frames"].append(dict(frame, position=[0.9, 0.9]))
    run(rows)
    assert not export(2)
    r["frames"].pop()
    r["frames"][0].pop("position")
    run(rows)


def test_metric_denominators():
    from collections import Counter

    from gva.scoring import metrics

    assert all(v is None for v in metrics(Counter()).values())
    assert metrics(Counter(frames=2, rejected=2, fn=1)) == dict(
        coverage=0,
        false_accept_rate=0,
        error_among_accepted=None,
        precision=None,
        recall=0,
        f1=0,
    )
    assert metrics(Counter(fp=2))["recall"] is None
    assert metrics(Counter(tp=2, fp=1, fn=3))["f1"] == 0.5
