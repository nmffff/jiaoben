from dataclasses import replace

import numpy as np

from gva.continuity import Evidence, recover
from gva.view import View
from gva.vision import Detection, Pose
from scripts.evaluate_holdout import symbol


def test_critical_resets():
    base = np.random.default_rng(954).integers(60, 160, (112, 160), dtype=np.uint8)
    whole = base.copy()
    whole[24:48, 30:62] = symbol()
    partial = base.copy()
    partial[24:48, 30:38] = symbol()[:, :8]
    pose = Pose(("a", "1"), (75, 50), 0, 1, 0.95)
    prev = Evidence(
        1,
        0,
        View.parse(160, 112, None),
        pose,
        whole,
        [("box", Detection((46, 36), (32, 24), 0.99))],
        [],
    )
    current = replace(prev, index=2, ms=100, gray=partial, direct=[])
    assert len(recover(prev, current)) == 1
    assert not recover(current, replace(current, index=3, ms=200))
    for changed in (
        dict(gray=base),
        dict(gray=255 - base),
        dict(index=3),
        dict(ms=300),
        dict(pose=replace(pose, area=("a", "2"))),
        dict(pose=replace(pose, center=(20, 55))),
        dict(pose=replace(pose, score=0.6)),
    ):
        assert not recover(prev, replace(current, **changed))


def test_temporal_text_requires_new_pixels_and_current_reading(monkeypatch, tmp_path):
    from gva import ocr
    from gva.review import regions

    img = np.zeros((112, 160), np.uint8)
    img[70:90, 50:100:3] = 220
    hint = dict(box=[50, 70, 50, 20], ocr_suggestion="调查")
    first = Evidence(
        1,
        0,
        View.parse(160, 112, None),
        Pose(("a", "1"), (75, 50), 0, 1, 0.95),
        img,
        [],
        [hint],
    )
    now = replace(first, index=2, ms=100, gray=img // 7, text=[])
    hints = now.text_hints(first)
    assert hints == [hint]
    assert not replace(now, gray=np.zeros_like(img)).text_hints(first)
    assert not replace(now, pose=replace(first.pose, area=("a", "2"))).text_hints(first)
    monkeypatch.setattr(ocr, "read_line", lambda *_: ocr.Reading("打开商店", 96, False))
    assert not regions(now.gray, tmp_path, hints)
    monkeypatch.setattr(ocr, "read_line", lambda *_: ocr.Reading("调查", 96, True))
    result = regions(now.gray, tmp_path, hints)
    assert result[0]["temporal"] and not result[0]["interaction"]
    assert not replace(now, index=3, ms=200).text_hints(replace(now, text=result))
