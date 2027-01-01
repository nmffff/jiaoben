import multiprocessing as mp
import subprocess
import sys
import time

import pytest

from gva.staging import lease, mark, prepare, recover


def _write(root, ready):
    with lease(root, "owner", True), lease(root, "worker", True):
        stage = root / "result"
        stage.mkdir()
        prepare(root)
        for name in ("rows", "trace"):
            (stage / name).write_bytes(b"partial")
        mark(root)
        ready.set()
        time.sleep(90)


def test_kill_and_restart(tmp_path):
    committed = tmp_path / "predictions.json"
    committed.write_bytes(b"keep")
    root = tmp_path / ".gva-predict-abcdefgh"
    root.mkdir()
    ctx = mp.get_context("spawn")
    ready = ctx.Event()
    child = ctx.Process(target=_write, args=(root, ready))
    child.start()
    try:
        assert ready.wait(20)
        with pytest.raises(OSError):
            recover(root)
    finally:
        child.kill()
        child.join(10)
        assert child.exitcode
        child.close()
    other = root / "user.txt"
    other.write_bytes(b"other")
    with pytest.raises(ValueError):
        recover(root)
    assert other.read_bytes() == b"other"
    other.rename(tmp_path / "user.txt")
    rows = root / "result/rows"
    old = tmp_path / "old"
    rows.rename(old)
    rows.write_bytes(b"replacement")
    with pytest.raises(ValueError):
        recover(root)
    assert rows.read_bytes() == b"replacement"
    rows.rename(tmp_path / "replacement")
    old.rename(rows)
    subprocess.run(
        [sys.executable, "main.py", "--recover-prediction", str(root)],
        check=True,
        timeout=30,
    )
    assert not root.exists() and committed.read_bytes() == b"keep"


@pytest.fixture
def scratch(tmp_path):
    root = tmp_path / ".gva-predict-01234567"
    root.mkdir()
    with lease(root, "owner", True), lease(root, "worker", True):
        (root / "result").mkdir()
        prepare(root)
    return root


@pytest.mark.parametrize(
    "phase", ["empty", "first", "partial", "copy", "rename", "ready", "committed"]
)
def test_boundaries(scratch, phase, monkeypatch):
    from gva import prediction_job as job

    root = scratch
    stage = root / "result"
    out = root.parent / "out"
    if phase != "empty":
        (stage / "rows").write_bytes(b"rows")
        mark(root)
    if phase not in ("empty", "first"):
        (stage / "trace").write_bytes(b"trace")
    if phase == "partial":
        with pytest.raises((OSError, ValueError)):
            recover(root)
        assert (stage / "trace").read_bytes() == b"trace"
        assert (stage / "rows").read_bytes() == b"rows"
        return
    if phase == "copy":
        mark(root)

        def fault(src, dst, *args):
            dst.write(src.read(1))
            raise OSError("injected")

        monkeypatch.setattr(job.shutil, "copyfileobj", fault)
        with pytest.raises(OSError, match="injected"):
            job.fresh_output(stage, journal=True)
    if phase in ("rename", "ready", "committed"):
        mark(root)
        publish = job.fresh_output(stage, journal=True)
        (publish / "rows").rename(publish / "predictions.json")
        if phase != "rename":
            (publish / "trace").rename(publish / "trace.json")
        if phase == "committed":
            publish.rename(out)
            with pytest.raises(ValueError):
                recover(root)
            assert (out / "predictions.json").read_bytes() == b"rows"
            assert (out / "trace.json").read_bytes() == b"trace"
            return
    recover(root)
    assert not root.exists()
    with pytest.raises(FileNotFoundError):
        recover(root)


@pytest.mark.parametrize("name", ["result", "proof", "owner", "worker", "receipt"])
def test_replacement(scratch, name):
    root = scratch
    path = root / name
    backup = root.parent / "original"
    path.rename(backup)
    if backup.is_dir():
        path.mkdir()
    else:
        path.write_bytes(backup.read_bytes())
    with pytest.raises(ValueError):
        recover(root)
    assert backup.exists() and path.exists()


def test_external_link(scratch, tmp_path):
    path = scratch / "result/rows"
    path.write_bytes(b"keep")
    mark(scratch)
    alias = tmp_path / "external"
    alias.hardlink_to(path)
    with pytest.raises(ValueError):
        recover(scratch)
    assert path.read_bytes() == alias.read_bytes() == b"keep"


def test_worker_lease_and_parent_binding(scratch, tmp_path):
    with lease(scratch, "worker"), pytest.raises(OSError):
        recover(scratch)
    other = tmp_path / "other"
    other.mkdir()
    moved = scratch.rename(other / scratch.name)
    with pytest.raises(ValueError):
        recover(moved)
    assert (moved / "receipt").exists()


def test_incomplete_receipt(scratch):
    (scratch / "receipt").write_bytes(b'{"name":')
    with pytest.raises(ValueError):
        recover(scratch)
    assert (scratch / "result").is_dir()
