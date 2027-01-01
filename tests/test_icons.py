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


def test_bank_snapshot():
    from gva.vision import _bank

    original = symbol()
    image = np.pad(original, 14)
    _bank.cache_clear()
    assert detect(image, original)
    assert detect(image, original.copy())
    assert _bank.cache_info().hits == 1
    original[:] = np.flipud(original)
    detect(image, original)
    assert _bank.cache_info().misses == 2


def test_oblique_evidence():
    from gva.vision import _visible

    icon = symbol()
    y, x = np.indices(icon.shape)
    crop = np.where(x - 16 > y - 12, icon, 95).astype(np.uint8)
    assert _visible(crop, icon) > 0.95
    assert _visible(icon, icon) == 0


def test_local_backend_restored():
    from gva.vision import _local_corr

    original = cv2.ipp.useIPP()
    try:
        for enabled in (True, False):
            cv2.ipp.setUseIPP(enabled)
            before = cv2.ipp.useIPP()
            assert _local_corr(symbol(), symbol())[0, 0] > 0.999
            assert cv2.ipp.useIPP() == before
            with pytest.raises(cv2.error):
                _local_corr(symbol(), symbol().astype(np.float32))
            assert cv2.ipp.useIPP() == before
    finally:
        cv2.ipp.setUseIPP(original)


def test_parallel_order_and_tie():
    from scripts.icon_trials import icons

    library = icons()
    image = np.hstack([library["gem"], library["box"]])
    assert classify_icons(image, library, parallel=True) == classify_icons(
        image, library, parallel=False
    )


@pytest.mark.parametrize("seed,index", [(960013, 7), (960013, 106), (9341767, 17)])
def test_partial_regression(seed, index):
    from itertools import islice
    from math import dist

    from scripts.icon_trials import icons, scenes

    _, image, truth = next(islice(scenes(seed, 24), index, None))
    hits = classify_icons(image, icons())
    assert len(hits) == len(truth)
    for label, center in truth:
        assert any(
            name == label and hit.score >= 0.84 and dist(hit.center, center) <= 4
            for name, hit in hits
        )


def test_refinement_respects_stricter_threshold():
    from itertools import islice

    from scripts.icon_trials import icons, scenes

    _, image, _ = next(islice(scenes(960013, 24), 7, None))
    assert not detect(image, icons()["gem"], threshold=0.9999)
