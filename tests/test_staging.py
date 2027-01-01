import multiprocessing as mp
import subprocess
import sys
import time

import pytest

from gva.staging import lease, mark, recover


def _write(root, ready):
    with lease(root, "owner", True), lease(root, "worker", True):
        stage = root / "result"
        stage.mkdir()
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
