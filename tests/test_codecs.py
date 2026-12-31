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
