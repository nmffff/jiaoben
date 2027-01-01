"""Linux 原创长片压力测试，完整扫描视频，稀疏执行定位。"""

import argparse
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


def benchmark(root: Path, uhd: bool = False) -> dict:
    rate = 1 if uhd else 2
    frames = 7200 * rate
    start_generation = time.monotonic()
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
    if uhd:
        spec["views"] = {
            "3840x2160": dict(roi=[80, 64, 160, 112], size=[160, 112], anchor=None)
        }
        canvas = np.zeros((2160, 3840), np.uint8)
    (inbox / "assets.json").write_text(json.dumps(spec))
    clip = root / "original.avi"
    with av.open(str(clip), "w") as f:
        s = f.add_stream("mpeg4" if uhd else "mjpeg", rate=rate)
        s.width, s.height, s.pix_fmt = 160, 112, "yuvj444p"
        if uhd:
            s.width, s.height, s.pix_fmt = 3840, 2160, "yuv420p"
            s.codec_context.thread_count = 2
        for n in range(frames):
            x, y = n % 320, (n // 320) * 4
            crop = image[y : y + 112, x : x + 160].copy()
            cv2.putText(crop, str(n), (1, 104), 0, 0.4, 255)
            if uhd:
                canvas[64:176, 80:240] = crop
                canvas[200:215, :] = 0
                canvas[200:215, n % 3800 : n % 3800 + 40] = 180
                crop = canvas
            for packet in s.encode(av.VideoFrame.from_ndarray(crop, format="gray")):
                f.mux(packet)
        for packet in s.encode():
            f.mux(packet)
    with clip.open("rb") as fp:
        digest = hashlib.file_digest(fp, "sha256").hexdigest()
    media = clip.rename(inbox / (digest + ".video"))
    tasks = root / "index.json"
    indices = [*range(0, frames, 300 * rate), frames - 1]
    tasks.write_text(
        json.dumps(
            [
                dict(source_id="original", media_sha256=digest, ms=i * (1000 // rate))
                for i in indices
            ]
        )
    )
    bind(inbox, tasks)
    start = time.monotonic()
    print(
        "generation_seconds", start - start_generation, media.stat().st_size, flush=True
    )
    run_prediction(inbox, None, out, 1800, None)
    elapsed = time.monotonic() - start
    for file, key in [("trace.json", "frames"), ("predictions.json", None)]:
        data = json.loads((out / file).read_bytes())
        assert [r["ms"] for r in (data[key] if key else data)] == [
            i * (1000 // rate) for i in indices
        ]
    return dict(
        media_bytes=media.stat().st_size,
        sha256=digest,
        frames=frames,
        fps=rate,
        uhd=uhd,
        tasks=len(indices),
        prediction_seconds=elapsed,
        child_peak_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
        output_bytes=sum(p.stat().st_size for p in out.iterdir()),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--uhd", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        print(json.dumps(benchmark(Path(temp), args.uhd)))
