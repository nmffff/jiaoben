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


def make(root, multi=False, occluded=False):
    seed = 382351 if multi else 947221
    inbox = root / "inbox"
    inbox.mkdir()

    def png(image):
        raw = cv2.imencode(".png", image)[1].tobytes()
        (inbox / (digest(raw) + ".png")).write_bytes(raw)
        return digest(raw)

    sources = []
    refs = []
    for i in range(2):
        rng = np.random.default_rng(seed + i)
        image = cv2.GaussianBlur(
            rng.integers(0, 256, (400, 520), dtype=np.uint8), (3, 3), 0
        )
        refs.append(dict(map="garden", floor=str(i), sha256=png(image)))
        path = root / f"{i}.avi"
        writer = cv2.VideoWriter(
            str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (384, 288)
        )
        frames = []
        for j in range(4 if multi else 2):
            x = 48 + 12 * j + (40 if j >= 2 else 0)
            crop = image[56:344, x : x + 384].copy()
            if occluded and j >= 2:
                crop.fill(100)
            writer.write(cv2.cvtColor(crop, cv2.COLOR_GRAY2BGR))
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
        proof.write_text(f"original seed {seed + i}")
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
            [
                dict(source_id="1", media_sha256=digest(raw), ms=t)
                for t in range(0, 400 if multi else 200, 100)
            ]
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


def sequence(root, occluded=False):
    plan, manifest, inbox = make(root, multi=True, occluded=occluded)
    data = json.loads(plan.read_bytes())
    first = {k: data.pop(k) for k in ("node", "interval", "zone")}
    second = dict(
        interval=[200, 300],
        node=dict(first["node"], landmark="gate"),
        zone=dict(first["zone"], landmark="gate", box=[0.57, 0.48, 0.63, 0.52]),
    )
    data.update(schema="verified-landmarks-v2", steps=[first, second])
    approve(plan, manifest, data)
    return plan, manifest, inbox


def approve(plan, manifest, data):
    audit = json.loads(manifest.read_bytes())
    audit["sources"][1]["route_review"] = dict(
        approved=True, reviewer="synthetic-check", steps=data["steps"]
    )
    manifest.write_text(json.dumps(audit))
    data["manifest_sha256"] = digest(manifest.read_bytes())
    plan.write_text(json.dumps(data))


def test_sequence(tmp_path, monkeypatch):
    args = sequence(tmp_path)
    monkeypatch.setattr(
        sys,
        "argv",
        ["main", "--verified-itinerary", *map(str, args), "--out", str(tmp_path)],
    )
    assert main() == 0
    report = json.loads(next(tmp_path.glob("itinerary-*/report.json")).read_text())
    assert report["confirmed"] == 2 and report["state"] == "finished"
    assert [(e["ms"], e["node"], e["action"]) for e in report["events"]] == [
        (0, 0, "confirm_again"),
        (100, 0, "checkpoint"),
        (200, 1, "confirm_again"),
        (300, 1, "checkpoint"),
    ]
    scores = [e["trace"]["pose_score"] for e in report["observations"]]
    print(scores)
    assert len(scores) == 4 and min(scores) >= 0.9


def test_invalid_sequence(tmp_path):
    plan, manifest, inbox = sequence(tmp_path)
    data = json.loads(plan.read_bytes())
    a, b = data["steps"]
    for change in [
        dict(source_id="0"),
        dict(steps=[a]),
        dict(steps=[b, a]),
        dict(steps=[a, dict(b, interval=[100, 200])]),
        dict(steps=[a, dict(b, node=dict(b["node"], floor="0"))]),
        dict(steps=[a, dict(b, node=a["node"])]),
        dict(steps=[a, dict(b, zone=dict(b["zone"], box=[0.49, 0.48, 0.7, 0.52]))]),
    ]:
        approve(plan, manifest, dict(data, **change))
        with pytest.raises(ValueError):
            verified(plan, manifest, inbox)
    plan.write_text(
        json.dumps(dict(data, manifest_sha256=digest(manifest.read_bytes())))
    )
    with pytest.raises(ValueError, match="复核"):
        verified(plan, manifest, inbox)


def test_changed_during_inference(tmp_path, monkeypatch):
    from gva import prediction_job

    args = sequence(tmp_path)
    original = prediction_job.fresh_output

    def change(*a, **kw):
        args[0].write_bytes(b"{}")
        return original(*a, **kw)

    monkeypatch.setattr(prediction_job, "fresh_output", change)
    with pytest.raises(ValueError, match="审核输入变化"):
        verified(*args)


def test_missing_visual_evidence(tmp_path):
    result = verified(*sequence(tmp_path, occluded=True))
    assert result["confirmed"] == 1 and result["state"] == "incomplete"
    assert [e["reason"] for e in result["events"][2:]] == ["lost", "lost"]


@pytest.mark.parametrize("reviewer", ["fixture", " FIXTURE ", ""])
def test_no_second_review(tmp_path, reviewer):
    plan, manifest, inbox = sequence(tmp_path)
    data = json.loads(manifest.read_bytes())
    data["sources"][1]["route_review"]["reviewer"] = reviewer
    manifest.write_text(json.dumps(data))
    spec = json.loads(plan.read_bytes())
    plan.write_text(
        json.dumps(dict(spec, manifest_sha256=digest(manifest.read_bytes())))
    )
    with pytest.raises(ValueError, match="复核"):
        verified(plan, manifest, inbox)


def test_signed_sequence(tmp_path, monkeypatch):
    import os
    import subprocess
    from pathlib import Path

    from gva.plan_signature import NAMESPACE, TOOL

    external = os.environ.get("GVA_SIGNED_CLI")
    plan, manifest, inbox = sequence(tmp_path)
    key = tmp_path / "trusted"
    other = tmp_path / "other"
    sig = tmp_path / "plan.json.sig"
    pub = key.with_suffix(".pub")

    def invoke(anchor=pub):
        args = [
            "--signed-itinerary",
            *map(str, [plan, manifest, inbox, anchor, sig]),
            "--out",
            str(tmp_path),
        ]
        if external:
            cli = Path(external).resolve(strict=True)
            command = [sys.executable, str(cli)] if cli.suffix == ".py" else [str(cli)]
            return subprocess.run(
                [*command, *args], cwd=tmp_path, timeout=120, check=False
            ).returncode
        monkeypatch.setattr(sys, "argv", ["main", *args])
        return main()

    if not TOOL.is_file():
        assert invoke() == 2 and not list(tmp_path.glob("itinerary-*"))
        if external:
            pytest.fail("缺少系统 OpenSSH，已拒绝，打包验签正例未验证")
        pytest.skip("缺少系统 OpenSSH")
    for target in (key, other):
        subprocess.run(
            [str(TOOL), "-q", "-t", "ed25519", "-N", "", "-f", str(target)],
            check=True,
            timeout=15,
        )
    signed = subprocess.run(
        [str(TOOL), "-Y", "sign", "-f", str(key), "-n", NAMESPACE, str(plan)],
        check=False,
        timeout=15,
    )
    if signed.returncode:
        assert invoke() == 2 and not list(tmp_path.glob("itinerary-*"))
        pytest.fail("系统 SSHSIG 签名不可用，拒绝验收")
    fingerprint = (
        subprocess.check_output(
            [str(TOOL), "-l", "-E", "sha256", "-f", str(pub)], timeout=15
        )
        .split()[1]
        .decode("ascii")
    )
    assert invoke() == 0
    report = json.loads(next(tmp_path.glob("itinerary-*/report.json")).read_bytes())
    assert report["confirmed"] == 2 and report["state"] == "finished"
    assert report["signer_fingerprint"] == fingerprint
    original_report = next(tmp_path.glob("itinerary-*/report.json")).read_bytes()
    assert invoke(other.with_suffix(".pub")) == 2
    for file in (plan, manifest, inbox / "assets.json"):
        raw = file.read_bytes()
        file.write_bytes(raw + b" ")
        assert invoke() == 2
        file.write_bytes(raw)
    content = bytearray(sig.read_bytes())
    content[-45] = 65 if content[-45] != 65 else 66
    sig.write_bytes(content)
    assert invoke() == 2
    sig.unlink()
    assert invoke() == 2
    assert len(list(tmp_path.glob("itinerary-*"))) == 1
    assert (
        next(tmp_path.glob("itinerary-*/report.json")).read_bytes() == original_report
    )
