import cv2
import numpy as np
import pytest

from gva.motion import extract, register


def test_translation():
    image = np.random.default_rng(1).integers(0, 256, (360, 640, 3), dtype=np.uint8)
    shifted = cv2.warpAffine(image, np.float32([[1, 0, 18], [0, 1, -9]]), (640, 360))
    motion = register(extract(image), extract(shifted))
    assert motion["dx"] == pytest.approx(18, abs=1)
    assert motion["dy"] == pytest.approx(-9, abs=1)


def test_ambiguous():
    image = np.tile(np.zeros((8, 8, 3), np.uint8), (45, 80, 1))
    image[::8, ::8] = 255
    features = extract(image)
    assert register(features, features) is None
