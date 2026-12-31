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
