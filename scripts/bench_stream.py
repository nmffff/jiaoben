"""Linux 原创长片压力测试，完整扫描视频，稀疏执行定位。"""

import hashlib
import json
import resource
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import av
import cv2
import numpy as np

from gva.prediction_job import run_prediction
from scripts.blind_demo import bind
from scripts.evaluate_holdout import symbol, texture


def benchmark(root: Path) -> dict:
    inbox, out = root / "inbox", root / "out"
    inbox.mkdir()
    out.mkdir()
    image = texture(np.random.default_rng(984312))

    def png(gray):
        data = cv2.imencode(".png", gray)[1].tobytes()
        key = hashlib.sha256(data).hexdigest()
        (inbox / (key + ".png")).write_bytes(data)
        return key

    spec = dict(
        approved=True,
        maps=[dict(map="synthetic", floor="0", sha256=png(image))],
        templates=[png(symbol())],
    )
    (inbox / "assets.json").write_text(json.dumps(spec))
    clip = root / "original.avi"
    with av.open(str(clip), "w") as f:
        s = f.add_stream("mjpeg", rate=2)
        s.width, s.height, s.pix_fmt = 160, 112, "yuvj444p"
        for n in range(14400):
            x, y = n % 320, (n // 320) * 4
            crop = image[y : y + 112, x : x + 160].copy()
            cv2.putText(crop, str(n), (1, 104), 0, 0.4, 255)
            for packet in s.encode(av.VideoFrame.from_ndarray(crop, format="gray")):
                f.mux(packet)
        for packet in s.encode():
            f.mux(packet)
    with clip.open("rb") as fp:
        digest = hashlib.file_digest(fp, "sha256").hexdigest()
    media = clip.rename(inbox / (digest + ".video"))
    tasks = root / "index.json"
    indices = [*range(0, 14400, 600), 14399]
    tasks.write_text(
        json.dumps(
            [
                dict(source_id="original", media_sha256=digest, ms=i * 500)
                for i in indices
            ]
        )
    )
    bind(inbox, tasks)
    start = time.monotonic()
    run_prediction(inbox, None, out, 600, None)
    elapsed = time.monotonic() - start
    for file, key in [("trace.json", "frames"), ("predictions.json", None)]:
        data = json.loads((out / file).read_bytes())
        assert [r["ms"] for r in (data[key] if key else data)] == [
            i * 500 for i in indices
        ]
    return dict(
        media_bytes=media.stat().st_size,
        sha256=digest,
        frames=14400,
        tasks=len(indices),
        prediction_seconds=elapsed,
        child_peak_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
        output_bytes=sum(p.stat().st_size for p in out.iterdir()),
    )


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        print(json.dumps(benchmark(Path(temp))))
