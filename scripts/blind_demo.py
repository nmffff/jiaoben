"""仅生成原创合成素材，审核目录与预测目录分离。"""

import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

from scripts.evaluate_holdout import symbol, texture


def make(
    root: Path,
    font_path: str | None = None,
    *,
    wide: bool = False,
    series: int | None = None,
) -> Path:
    audit = root / "audit"
    inbox = root / "inbox"
    audit.mkdir(parents=True)
    inbox.mkdir()

    def png(image: np.ndarray) -> str:
        raw = cv2.imencode(".png", image)[1].tobytes()
        digest = hashlib.sha256(raw).hexdigest()
        (inbox / (digest + ".png")).write_bytes(raw)
        return digest

    seed = 70105 if series is None else series
    views = {}
    refs = []
    sources = []
    for i in range(4):
        rng = np.random.default_rng(seed + i)
        image = texture(rng)
        name, floor = f"scene-{i // 2}", str(i % 2)
        if i in (1, 2):
            refs.append(dict(map=name, floor=floor, sha256=png(image)))
        path = audit / f"{i}.avi"
        size = (
            [(1280, 720), (1920, 1080), (2560, 1440), (3840, 2160)][i]
            if wide
            else (160, 112)
        )
        factor = i + 1 if wide else 1
        if wide:
            views[f"{size[0]}x{size[1]}"] = dict(
                roi=[80, 64, 160 * factor, 112 * factor],
                size=[160, 112],
                anchor=[0.625, 0.375],
            )
        if series is not None and not wide:
            size = (400, 240)
            views["400x240"] = dict(
                roi=[80, 64, 160, 112], size=[160, 112], anchor=None
            )
        writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, size)
        if not writer.isOpened():
            raise OSError("MJPEG")
        labels = []
        for j in range(3 if series is None else 7):
            x, y = 40 + 70 * j, 60 + 20 * i
            if series is not None:
                x = 40 if j < 6 else 240
            crop = image[y : y + 112, x : x + 160].copy()
            targets = []
            if j != 1 if series is None else j not in (4, 6):
                icon = symbol()
                if j == 2 or (series is not None and j == 1):
                    icon[:, 8:] = crop[24:48, 38:62]
                crop[24:48, 30:62] = icon
                targets = [[46 / 160, 36 / 112]]
            if font_path and (j == 1 or series is not None):
                from PIL import Image, ImageDraw, ImageFont

                line = Image.new("L", (160, 62), 240)
                ImageDraw.Draw(line).text(
                    (80, 31),
                    ("确认", "打开", "打开商店", "调查")[i]
                    if series is None
                    else ("调查", "调查", "调查", "调查", "打开商店", "调查", "确认")[
                        j
                    ],
                    font=ImageFont.truetype(font_path, 26),
                    anchor="mm",
                    fill=20,
                )
                if series is not None and j == 1:
                    line = line.point(lambda x: 100 + x * 0.18)
                crop[50:] = np.asarray(line)
            if wide or series is not None:
                canvas = cv2.resize(texture(rng), size)
                canvas[-40:-16, -60:-28] = symbol()
                canvas[64 : 64 + 112 * factor, 80 : 80 + 160 * factor] = cv2.resize(
                    crop, None, fx=factor, fy=factor, interpolation=cv2.INTER_NEAREST
                )
                crop = canvas
                if targets:
                    targets = [
                        [(80 + 46 * factor) / size[0], (64 + 36 * factor) / size[1]]
                    ]
            writer.write(cv2.cvtColor(crop, cv2.COLOR_GRAY2BGR))
            labels.append(
                dict(
                    ms=j * 100,
                    reviewed=True,
                    position=[(x + 100) / 480, (y + 42) / 360]
                    if wide
                    else [(x + 80) / 480, (y + 56) / 360],
                    chests=targets,
                )
            )
        writer.release()
        media = path.read_bytes()
        digest = hashlib.sha256(media).hexdigest()
        if i:
            (inbox / (digest + ".video")).write_bytes(media)
        proof = audit / f"origin{i}.txt"
        proof.write_text(f"synthetic seed {seed + i}", encoding="utf8")
        sources.append(
            dict(
                source_id=f"s{i}",
                name="synthetic",
                version="1",
                map=name,
                floor=floor,
                url=f"https://example.invalid/{i}",
                permission="original synthetic",
                reviewer="demo",
                quality="fixture",
                acquired_utc="2020-01-01T00:00:00Z",
                split="holdout" if i else "train",
                approved=True,
                purposes=["training", "evaluation"],
                frames=labels,
                media=path.name,
                media_sha256=digest,
                evidence=proof.name,
                evidence_sha256=hashlib.sha256(proof.read_bytes()).hexdigest(),
            )
        )
    manifest = audit / "manifest.json"
    manifest.write_text(json.dumps(dict(schema=1, sources=sources)), encoding="utf8")
    (inbox / "assets.json").write_text(
        json.dumps(
            dict(
                approved=True,
                maps=refs,
                templates=[png(symbol())],
                **({"views": views} if views else {}),
            )
        ),
        encoding="utf8",
    )
    return manifest


def bind(inbox: Path, tasks: Path) -> None:
    raw = tasks.read_bytes()
    spec = inbox / "assets.json"
    data = json.loads(spec.read_text(encoding="utf8"))
    data["tasks_sha256"] = hashlib.sha256(raw).hexdigest()
    spec.write_text(json.dumps(data, indent=2), encoding="utf8")
    (inbox / "tasks.json").write_bytes(raw)


if __name__ == "__main__":
    import argparse

    from gva.scoring import blind_tasks

    parser = argparse.ArgumentParser()
    parser.add_argument("base", type=Path)
    parser.add_argument("font", nargs="?")
    parser.add_argument("--series", type=int)
    parser.add_argument("--wide", action="store_true")
    args = parser.parse_args()
    base = args.base
    approved = make(base, args.font, wide=args.wide, series=args.series)
    tasks = base / "audit/tasks.json"
    tasks.write_text(json.dumps(blind_tasks(approved)), encoding="utf8")
    bind(base / "inbox", tasks)
