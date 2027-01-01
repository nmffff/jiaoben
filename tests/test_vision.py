from math import dist

import cv2
import numpy as np
import pytest

from gva.vision import Atlas, Calibration, Pose, Tracker, detect, prompts
from scripts.evaluate_holdout import evaluate, scenes, symbol, texture


def test_transform_and_reject():
    for atlas, crop, kind, area, center, angle, scale, _ in scenes(334, 5):
        p = atlas.search(crop)
        if kind in {"wrong", "periodic"}:
            assert p is None
        else:
            assert p and p.area == area and dist(p.center, center) < 2
            assert abs(p.angle - angle) < 1 and abs(p.scale - scale) < 0.02


def test_indistinguishable_floors():
    image = texture(np.random.default_rng(7))
    atlas = Atlas({("A", "1"): image, ("A", "2"): image.copy()})
    assert atlas.search(image[50:210, 100:324]) is None


def test_many():
    icon = symbol()
    gray = np.zeros((128, 200), np.uint8)
    gray[10:34, 10:42] = icon
    gray[60:96, 110:158] = cv2.resize(icon, (48, 36))
    assert {d.center for d in detect(gray, icon)} == {(26, 22), (134, 78)}
    assert not detect(np.zeros_like(gray), icon)


def test_ocr_candidates():
    image = np.zeros((90, 260), np.uint8)
    cv2.putText(image, "OPEN", (35, 50), cv2.FONT_HERSHEY_SIMPLEX, 1, 255, 2)
    assert prompts(image)[0]["text"] == ""
    assert prompts(image, lambda _: "打开")[0]["interaction"]
    assert not prompts(image, lambda _: "购买")[0]["interaction"]


def test_abstention():
    cal = Calibration.fit([(0.9, True)] * 8 + [(0.5, True)] * 4 + [(0.1, False)] * 6)
    assert not cal.accepts(0.5) and not cal.accepts(0.1)
    assert not cal.accepts(float("nan"))
    a = Pose(("M", "1"), (10, 10), 0, 1, 0.9)
    b = Pose(("M", "2"), (20, 20), 0, 1, 0.9)
    track = Tracker(cal)
    assert track.update(a) == ("located", a)
    assert track.update(None) == ("relocalize", None)
    assert track.update(b) == ("confirm", None)
    assert track.update(b) == ("located", b)
    for _ in range(4):
        track.update(None)
    assert track.update(a) == ("stopped", None)


def test_calibration():
    with pytest.raises(ValueError):
        evaluate(101, 101)
    cal = Calibration.fit([(0.3, True)] * 6 + [(0.7, False)] * 6)
    assert cal.probability(0.3) == cal.probability(0.7) == 0.5
    assert not cal.accepts(0.95)


def test_recovery_evidence(tmp_path):
    import json

    from gva.recovery import Recovery

    folder = tmp_path / "events"
    audit = Recovery(
        Tracker(Calibration.fit([(0.98, True)] * 20)), folder, save_frames=True
    )
    good = Pose(("A", "2"), (12, 12), 0, 1, 0.98)
    gray = np.zeros((400, 800), np.uint8)
    assert audit.observe(100, good) == ("located", good)
    assert audit.observe(200, good, "occluded", gray) == ("relocalize", None)
    assert audit.observe(300, good) == ("confirm", None)
    assert audit.observe(400, good) == ("located", good)
    assert audit.observe(500, good, "popup") == ("stopped", None)
    assert audit.observe(600, good) == ("stopped", None)
    log = [
        json.loads(s)
        for s in (folder / "events.jsonl").read_text(encoding="utf8").splitlines()
    ]
    assert len(log) == 5 and log[1]["review_ms"] == 100 and log[-1]["review_ms"] == 400
    assert (folder / log[1]["evidence"]).is_file()


@pytest.mark.parametrize("state", ["cancel", "unfocused", "combat", "error", "invalid"])
def test_no_stale_pose(tmp_path, state):
    from gva.recovery import Recovery

    audit = Recovery(Tracker(Calibration.fit([(0.98, True)] * 20)), tmp_path / "out")
    assert audit.observe(0, None, state) == ("stopped", None)
    assert audit.observe(1, None) == ("stopped", None)


def test_invalid_clock(tmp_path):
    from gva.recovery import Recovery

    audit = Recovery(Tracker(Calibration.fit([(0.98, True)] * 20)), tmp_path / "out")
    audit.observe(0, None)
    assert audit.observe(0, None) == ("stopped", None)


def test_soft_reference():
    atlas, crop, kind, area, center, *_ = list(scenes(2908, 8))[-1]
    assert kind == "blur"
    p = atlas.search(crop)
    assert p and p.area == area and dist(p.center, center) < 2


def test_evaluation_without_accepts():
    result = evaluate(788, 961, 2)
    assert result["total"]["coverage"] == 0
    assert result["total"]["selective_risk"] is None
    assert result["cases"]["wrong"]["p95_px_deg_scale"] is None


def test_intermediate_scale_rotation():
    image = np.full((112, 150), 120, np.uint8)
    patch = cv2.resize(symbol(), None, fx=0.81, fy=0.81)
    h, w = patch.shape
    image[25 : 25 + h, 40 : 40 + w] = cv2.warpAffine(
        patch,
        cv2.getRotationMatrix2D((w / 2, h / 2), 7, 1),
        (w, h),
        borderMode=cv2.BORDER_REPLICATE,
    )
    hits = detect(image, symbol())
    assert len(hits) == 1 and dist(hits[0].center, (40 + w // 2, 25 + h // 2)) < 2
