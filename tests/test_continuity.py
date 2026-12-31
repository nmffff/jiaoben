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
