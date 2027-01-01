"""仅用常规构建生成原创样本，不在候选中添加编码器。"""

from pathlib import Path

import av
import numpy as np


def generate(folder: Path):
    folder.mkdir(parents=True, exist_ok=False)
    for ext in ("mp4", "mkv", "avi"):
        with av.open(str(folder / ("sample." + ext)), "w") as writer:
            s = writer.add_stream("mjpeg" if ext == "avi" else "mpeg4", rate=25)
            s.width, s.height = 160, 96
            s.pix_fmt = "yuvj420p" if ext == "avi" else "yuv420p"
            if ext == "mp4":
                s.codec_context.max_b_frames = 2
            for i in range(40):
                img = np.full((96, 160, 3), i * 3, np.uint8)
                img[:, i * 3 : i * 3 + 14] = 220
                frame = av.VideoFrame.from_ndarray(img, format="bgr24")
                frame.pts = i
                writer.mux(s.encode(frame))
            writer.mux(s.encode())


if __name__ == "__main__":
    generate(Path("playback-fixtures"))
