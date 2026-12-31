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
