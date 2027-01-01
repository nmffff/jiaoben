import json

import pytest

from scripts.compare_codecs import compare


def test_distinct_builds(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    for folder in (a, b):
        path = folder / "notices"
        path.mkdir(parents=True)
        dll = "libs/avcodec-62.dll"
        (path / "relocation.json").write_text(json.dumps(dict(modules=[dll])))
        audit = dict(
            pyav=folder.name,
            ffmpeg=folder.name,
            binaries=[dict(file=dll, sha256="same")],
        )
        inventory = path / "binary-audit.json"
        inventory.write_text(json.dumps(audit))
    with pytest.raises(ValueError):
        compare(a, b)
    audit["binaries"][0]["sha256"] = "different"
    inventory.write_text(json.dumps(audit))
    assert not compare(a, b)["release_approved"]
    (path / "relocation.json").write_text(json.dumps(dict(modules=[])))
    with pytest.raises(ValueError):
        compare(a, b)


def test_opencv_evidence(monkeypatch, tmp_path):
    import hashlib

    import cv2

    from gva.codec_runtime import opencv_info
    from scripts import windows_candidate as candidate

    info = opencv_info()
    assert "FFMPEG:" in info["video_io"]
    assert (
        not info["encoder_allowlist_verified"] and not info["runtime_backend_verified"]
    )
    monkeypatch.setattr(cv2, "getBuildInformation", lambda: "FFMPEG: YES")
    with pytest.raises(RuntimeError):
        opencv_info()
    entries = []
    for name in ("cv2.pyd", "opencv_videoio_ffmpeg64.dll", "other.dll"):
        (tmp_path / name).write_bytes(b"fixture")
        entries.append(dict(file=name, sha256=hashlib.sha256(b"fixture").hexdigest()))
    monkeypatch.setattr(
        candidate,
        "pe_imports",
        lambda path: {"import": ["system.dll"], "delay_import": []},
    )
    assert len(candidate.opencv_files(tmp_path, entries)) == 2
    with pytest.raises(ValueError, match="PE"):
        candidate.opencv_files(tmp_path, entries[1:])
    (tmp_path / entries[1]["file"]).write_bytes(b"changed")
    with pytest.raises(ValueError, match="摘要"):
        candidate.opencv_files(tmp_path, entries)


def test_pe_graph(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from scripts import pe_graph

    monkeypatch.setattr(pe_graph, "distribution", lambda _: SimpleNamespace(files=[]))
    entries = []
    for name in ("main.exe", "a/lib.dll", "b/LIB.DLL", "deep.pyd"):
        f = tmp_path / name
        f.parent.mkdir(exist_ok=True)
        f.write_bytes(name.encode())
        entries.append(dict(file=name, sha256=pe_graph.fingerprint(f)))

    def inspect(path):
        return {
            "import": ["Lib.dll"] if path.name == "main.exe" else ["outside.dll"],
            "delay_import": ["deep.pyd"],
        }

    data = pe_graph.graph(tmp_path, entries, inspect)
    assert data["ambiguous"]["lib.dll"] == ["a/lib.dll", "b/LIB.DLL"]
    assert data["nodes"]["a/lib.dll"]["edges"]["deep.pyd"] == ["deep.pyd"]
    assert data["external_or_unresolved"] == ["outside.dll"]
    (tmp_path / "main.exe").write_bytes(b"other")
    with pytest.raises(ValueError, match="摘要"):
        pe_graph.graph(tmp_path, entries, inspect)
