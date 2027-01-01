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


@pytest.mark.parametrize(
    "size", [(1920, 1080), (1920, 1200), (2560, 1440), (2560, 1600), (3840, 2160)]
)
@pytest.mark.parametrize(("angle", "scale"), [(3, 1.02), (-5, 0.96)])
def test_affine_truth(size, angle, scale):
    # 真值由几何变换参数给定，不依赖配准结果或模拟器状态。
    image = cv2.resize(
        np.random.default_rng(32).integers(0, 256, (120, 214, 3), dtype=np.uint8),
        (640, 360),
    )
    matrix = cv2.getRotationMatrix2D((320, 180), angle, scale)
    matrix[:, 2] += [12, -7]
    shifted = cv2.warpAffine(image, matrix, (640, 360))
    shifted[:90, :160] = 0
    motion = register(
        extract(cv2.resize(image, size)), extract(cv2.resize(shifted, size))
    )
    assert motion is not None
    assert motion["dx"] == pytest.approx(12, abs=0.6)
    assert motion["dy"] == pytest.approx(-7, abs=0.6)
    assert motion["rotation_deg"] == pytest.approx(angle, abs=0.3)
    assert motion["scale"] == pytest.approx(scale, abs=0.01)
    assert motion["median_error_px"] < 1.5
