import numpy as np
import pytest

from gva.capture import Monitor, region


def test_region():
    assert region((-1200, 20, 1000, 800), (0.1, 0.2, 0.8, 1)) == (-1100, 180, -400, 820)
    with pytest.raises(ValueError):
        region((0, 0, 1, 1), (0, 0, 2, 1))


def test_freeze():
    m = Monitor()
    img = np.zeros((180, 320, 3), np.uint8)
    assert m.classify(img, 0) == "active"
    assert m.classify(img, 3) == "frozen"
    assert m.classify(None, 4) == "lost"
    assert m.classify(img, 9) == "active"
