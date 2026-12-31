import cv2
import numpy as np
import pytest

from gva.ocr import read_line
from gva.vision import Atlas, Pose, classify_icons, detect
from scripts.evaluate_holdout import symbol, texture


@pytest.mark.parametrize(
    ("scale", "theta", "half"), [(0.51, 8, False), (0.95, -43, False), (1, 6, True)]
)
def test_difficult(scale, theta, half):
    icon = symbol()
    patch = cv2.resize(icon, None, fx=scale, fy=scale)
    h, w = patch.shape
    patch = cv2.warpAffine(
        patch,
        cv2.getRotationMatrix2D((w / 2, h / 2), theta, 1),
        (w, h),
        borderMode=cv2.BORDER_REPLICATE,
    )
    img = np.random.default_rng(995).integers(42, 186, (80, 108), dtype=np.uint8)
    cut = w // 2 if half else 0
    img[20 : 20 + h, 30 + cut : 30 + w] = patch[:, cut:]
    hits = detect(img, icon)
    assert (
        len(hits) == 1
        and np.linalg.norm(np.subtract(hits[0].center, (30 + w // 2, 20 + h // 2))) <= 3
    )


def test_label_tie():
    icon = symbol()
    assert not classify_icons(np.pad(icon, 16), {"a": icon, "b": icon.copy()})


@pytest.mark.parametrize(
    ("area", "pos", "angle", "scale"),
    [
        (("a", "2"), (40, 40), 0, 1),
        (("a", "1"), (50, 40), 0, 1),
        (("a", "1"), (40, 40), 10, 1),
        (("a", "1"), (40, 40), 0, 1.3),
    ],
)
def test_high_conflict(monkeypatch, area, pos, angle, scale):
    image = texture(np.random.default_rng(7))
    atlas = Atlas({("a", "1"): image})
    results = iter(
        [Pose(("a", "1"), (40, 40), 0, 1, 0.99), Pose(area, pos, angle, scale, 0.95)]
    )
    monkeypatch.setattr(atlas, "_match", lambda *args: next(results))
    assert atlas.search(image[:80, :140]) is None


def test_ocr_missing(tmp_path):
    with pytest.raises(FileNotFoundError):
        read_line(np.zeros((20, 100), np.uint8), tmp_path)
