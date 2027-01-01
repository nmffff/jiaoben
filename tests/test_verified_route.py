import hashlib
import json
import sys

import cv2
import numpy as np
import pytest

from gva.verified_route import verified
from main import main
from scripts.evaluate_holdout import symbol


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def make(root):
    inbox = root / "inbox"
    inbox.mkdir()

    def png(image):
        raw = cv2.imencode(".png", image)[1].tobytes()
        (inbox / (digest(raw) + ".png")).write_bytes(raw)
        return digest(raw)

    sources = []
    refs = []
    for i in range(2):
        rng = np.random.default_rng(947221 + i)
        image = cv2.GaussianBlur(
            rng.integers(0, 256, (400, 520), dtype=np.uint8), (3, 3), 0
        )
        refs.append(dict(map="garden", floor=str(i), sha256=png(image)))
        path = root / f"{i}.avi"
        writer = cv2.VideoWriter(
            str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (384, 288)
        )
        frames = []
        for j in range(2):
            x = 48 + 12 * j
            writer.write(cv2.cvtColor(image[56:344, x : x + 384], cv2.COLOR_GRAY2BGR))
            frames.append(
                dict(
                    reviewed=True,
                    ms=100 * j,
                    position=[(x + 192) / 520, 0.5],
                    chests=[],
                )
            )
        writer.release()
        raw = path.read_bytes()
        proof = root / f"{i}.txt"
        proof.write_text(f"original seed {947221 + i}")
        sources.append(
            dict(
                source_id=str(i),
                map="garden",
                floor=str(i),
                name="garden",
                version="1",
                url=f"https://example.invalid/{i}",
                permission="original",
                reviewer="fixture",
                quality="synthetic",
                acquired_utc="2020-01-01T00:00:00Z",
                split="holdout" if i else "train",
                approved=True,
                purposes=["training", "evaluation"],
                frames=frames,
                media=path.name,
                media_sha256=digest(raw),
                evidence=proof.name,
                evidence_sha256=digest(proof.read_bytes()),
            )
        )
    (inbox / (digest(raw) + ".video")).write_bytes(raw)
    manifest = root / "manifest.json"
    manifest.write_text(json.dumps(dict(schema=1, sources=sources)))
    tasks = inbox / "tasks.json"
    tasks.write_text(
        json.dumps(
            [dict(source_id="1", media_sha256=digest(raw), ms=t) for t in (0, 100)]
        )
    )
    assets = inbox / "assets.json"
    assets.write_text(
        json.dumps(
            dict(
                approved=True,
                tasks_sha256=digest(tasks.read_bytes()),
                maps=refs,
                templates=[png(symbol())],
                views={
                    "384x288": dict(
                        roi=[0, 0, 384, 288], size=[384, 288], anchor=[0.5, 0.5]
                    )
                },
            )
        )
    )
    plan = root / "plan.json"
    plan.write_text(
        json.dumps(
            dict(
                schema="verified-landmark-v1",
                manifest_sha256=digest(manifest.read_bytes()),
                assets_sha256=digest(assets.read_bytes()),
                source_id="1",
                media_sha256=digest(raw),
                interval=[0, 100],
                node=dict(kind="landmark", area="garden", floor="1", landmark="bridge"),
                zone=dict(
                    map="garden",
                    floor="1",
                    landmark="bridge",
                    box=[0.45, 0.48, 0.50, 0.52],
                ),
            )
        )
    )
    return plan, manifest, inbox


def test_verified(tmp_path, monkeypatch):
    args = make(tmp_path)
    monkeypatch.setattr(
        sys,
        "argv",
        ["main", "--verified-itinerary", *map(str, args), "--out", str(tmp_path)],
    )
    assert main() == 0
    report = json.loads(next(tmp_path.glob("itinerary-*/report.json")).read_text())
    print([e["trace"]["pose_score"] for e in report["observations"]])
    assert [e["action"] for e in report["events"]] == ["confirm_again", "checkpoint"]
    assert report["confirmed"] == 1 and report["state"] == "finished"
    plan, manifest, inbox = args
    data = json.loads(plan.read_bytes())
    for change in [
        dict(interval=[0, 101]),
        dict(media_sha256="0" * 64),
        dict(node=dict(data["node"], floor="0")),
        dict(zone=dict(data["zone"], box=[0, 0, 0.1, 0.1])),
    ]:
        plan.write_text(json.dumps(dict(data, **change)))
        with pytest.raises(ValueError):
            verified(*args)
    plan.write_text(json.dumps(data))
    (tmp_path / "1.avi").write_bytes(b"changed")
    with pytest.raises(ValueError, match="media"):
        verified(*args)
