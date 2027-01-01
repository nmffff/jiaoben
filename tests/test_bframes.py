"""用原生 MPEG-4 编码器制造含双向预测帧的 MP4。"""

import av
import numpy as np
import pytest

from gva.decoder import Diagnostics, replay
from gva.video import analyze


def bframes(path):
    with av.open(str(path), "w", options={"movflags": "+faststart"}) as output:
        stream = output.add_stream("mpeg4", rate=25)
        stream.width, stream.height = 160, 96
        stream.pix_fmt = "yuv420p"
        stream.codec_context.max_b_frames = 2
        stream.codec_context.gop_size = 15
        for i in range(100):
            img = np.full((96, 160, 3), i, np.uint8)
            img[:, i : i + 10] = 225
            frame = av.VideoFrame.from_ndarray(img, format="bgr24")
            frame.pts = i
            output.mux(stream.encode(frame))
        output.mux(stream.encode())
    with av.open(str(path)) as container:
        assert container.streams.video[0].codec_context.has_b_frames
    return path


def test_b_seek(tmp_path):
    p = bframes(tmp_path / "b.mp4")
    expected = list(replay(p))
    for i in [14, 15, 16, 77, 99]:
        d = Diagnostics()
        t, image = next(replay(p, start=i / 25 - 0.001, diagnostics=d))
        assert t == expected[i][0] and np.array_equal(image, expected[i][1])


def test_b_cut(tmp_path):
    p = bframes(tmp_path / "broken.mp4")
    data = p.read_bytes()
    p.write_bytes(data[: len(data) * 2 // 3])
    with pytest.raises(ValueError):
        analyze(p, tmp_path / "out")
    assert not list((tmp_path / "out").iterdir())
