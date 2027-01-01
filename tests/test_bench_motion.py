import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import bench_motion as bench


def test_preflight(tmp_path, monkeypatch):
    monkeypatch.setattr(
        bench.shutil, "disk_usage", lambda _: SimpleNamespace(free=3584 * 1024**2)
    )
    monkeypatch.setattr(
        bench.subprocess, "run", lambda *a, **kw: pytest.fail("启动编码")
    )
    args = ["--work-dir", str(tmp_path), "--seconds", "7200"]
    assert bench.main([*args, "--check-only"]) == 1
    with pytest.raises(OSError, match="空间不足"):
        bench.main(args)
    assert bench.main(["--check-only"]) == 0
    assert bench.main(["--check-only", "--reserve-mib", "3000"]) == 1
    with pytest.raises(SystemExit):
        bench.main(["--reserve-mib", "899"])
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "failure", [subprocess.TimeoutExpired, subprocess.CalledProcessError]
)
def test_timeout_cleanup(tmp_path, monkeypatch, failure):
    pytest.importorskip("resource")
    sibling = tmp_path / "motion.mp4"
    sibling.write_bytes(b"keep")
    monkeypatch.setattr(
        bench.shutil, "disk_usage", lambda _: SimpleNamespace(free=10**10)
    )

    def timeout(cmd, **kwargs):
        Path(cmd[-1]).write_bytes(b"partial")
        if failure is subprocess.CalledProcessError:
            raise failure(1, cmd)
        raise failure(cmd, kwargs["timeout"])

    monkeypatch.setattr(bench.subprocess, "run", timeout)
    with pytest.raises(failure):
        bench.main(["--work-dir", str(tmp_path)])
    assert list(tmp_path.iterdir()) == [sibling]
    assert sibling.read_bytes() == b"keep"
