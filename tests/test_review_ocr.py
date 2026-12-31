import numpy as np
import pytest

from gva import ocr, review


@pytest.mark.parametrize("accepted", [True, False])
def test_review_suggestions(monkeypatch, tmp_path, accepted):
    image = np.zeros((60, 140), np.uint8)
    image[15:35, 20:90] = 24
    assert not review.regions(image, None)
    monkeypatch.setattr(
        ocr,
        "read_line",
        lambda *_: ocr.Reading("打开", 90 if accepted else 42, accepted),
    )
    box = review.regions(image, tmp_path)[0]
    assert box["ocr_suggestion"] == ("打开" if accepted else "")
    assert not box["interaction"] and not box["text"]


def test_no_noise_gain():
    image = np.arange(120, dtype=np.uint8).reshape(12, 10) % 10
    assert np.array_equal(ocr.stretch(image), image)
