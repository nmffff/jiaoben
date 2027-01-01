import json
from threading import Timer

import pytest

from gva.predict import predict
from gva.prediction_job import run_prediction
from gva.scoring import blind_tasks
from scripts.blind_demo import bind, make


def test_job_limits(tmp_path):
    manifest = make(tmp_path)
    inbox = tmp_path / "inbox"
    tasks = tmp_path / "approved.json"
    tasks.write_text(json.dumps(blind_tasks(manifest)))
    bind(inbox, tasks)
    out = tmp_path / "results"
    out.mkdir()
    with pytest.raises(ValueError, match="超时"):
        run_prediction(inbox, None, out, 0.01, None)
    cancel = tmp_path / "cancel"
    timer = Timer(0.2, cancel.touch)
    timer.start()
    try:
        with pytest.raises(ValueError, match="取消"):
            run_prediction(inbox, None, out, 30, cancel)
    finally:
        timer.join()
    assert not list(out.iterdir())
    (inbox / "tasks.json").write_bytes(b" " * 1048577)
    with pytest.raises(ValueError, match="清单大小"):
        predict(inbox)


def test_no_space(tmp_path, monkeypatch):
    from gva import prediction_job

    def full(*_):
        raise ValueError("磁盘不足")

    monkeypatch.setattr(prediction_job, "reserve", full)
    with pytest.raises(ValueError, match="磁盘"):
        run_prediction(tmp_path, None, tmp_path, 1, None)
    assert not list(tmp_path.iterdir())


def test_worker_overflow(tmp_path, monkeypatch):
    from gva import prediction_job

    monkeypatch.setattr(prediction_job, "OUTPUT_LIMIT", 64)
    monkeypatch.setattr(
        prediction_job, "predict", lambda *_, emit: emit({"field": "a" * 100}, {})
    )
    prediction_job._worker(tmp_path, None, tmp_path)
    assert "预算" in (tmp_path / "error").read_text(encoding="utf8")
    assert not (tmp_path / "predictions.json").exists()


def test_stream_commit(tmp_path):
    manifest = make(tmp_path)
    tasks = tmp_path / "index"
    tasks.write_text(json.dumps(blind_tasks(manifest)))
    inbox = tmp_path / "inbox"
    bind(inbox, tasks)
    out = tmp_path / "out"
    out.mkdir()
    run_prediction(inbox, None, out, 30, None)
    rows, trace = predict(inbox)
    for name, value in (("predictions", rows), ("trace", trace)):
        assert json.loads((out / (name + ".json")).read_bytes()) == json.loads(
            json.dumps(value)
        )
    with pytest.raises(ValueError, match="目录必须为空"):
        run_prediction(inbox, None, out, 30, None)
    (tmp_path / "alias").hardlink_to(inbox / "tasks.json")
    with pytest.raises(ValueError, match="普通文件"):
        predict(inbox)


def test_cancel_at_commit(tmp_path, monkeypatch):
    from pathlib import Path

    manifest = make(tmp_path)
    tasks = tmp_path / "index"
    tasks.write_text(json.dumps(blind_tasks(manifest)))
    inbox = tmp_path / "inbox"
    bind(inbox, tasks)
    out = tmp_path / "out"
    out.mkdir()
    cancel = tmp_path / "cancel"
    original = Path.rmdir

    def interrupt(path):
        original(path)
        if path == out:
            cancel.touch()

    monkeypatch.setattr(Path, "rmdir", interrupt)
    with pytest.raises(ValueError, match="取消"):
        run_prediction(inbox, None, out, 60, cancel)
    assert not list(out.iterdir())
    assert not list(tmp_path.rglob("predictions.json"))


def test_restricted_prediction(tmp_path, record_testsuite_property):
    import subprocess
    import sys

    manifest = make(tmp_path)
    tasks = tmp_path / "index"
    tasks.write_text(json.dumps(blind_tasks(manifest)))
    inbox = tmp_path / "inbox"
    bind(inbox, tasks)
    out = tmp_path / "out"
    out.mkdir()
    if sys.platform == "win32":
        with pytest.raises(ValueError, match="整进程"):
            run_prediction(inbox, None, out, 90, None, restricted=True)
        assert not list(out.iterdir())
        run_prediction(inbox, None, out, 90, None, windows_threads=True)
        assert len(json.loads((out / "predictions.json").read_bytes())) == 9
        assert not (inbox / "blocked").exists()
        return
    probe = subprocess.run(
        [
            sys.executable,
            "-c",
            """
from pathlib import Path
import sys
from gva.restrict import restrict_files
root=Path(sys.argv[1])
try:
    restrict_files(root/'inbox',root/'out')
except OSError:
    sys.exit(77)
(root/'inbox/tasks.json').read_bytes()
for path,mode in [(root/'index','rb'),(root/'inbox/forbidden','xb')]:
    try:
        path.open(mode)
    except PermissionError:
        continue
    raise AssertionError("unexpected access")
""",
            str(tmp_path),
        ],
        timeout=20,
    )
    record_testsuite_property("landlock_probe", str(probe.returncode))
    if probe.returncode == 77:
        with pytest.raises(ValueError):
            run_prediction(inbox, None, out, 60, None, restricted=True)
        assert not list(out.iterdir())
    else:
        assert probe.returncode == 0
        run_prediction(inbox, None, out, 60, None, restricted=True)
        assert len(json.loads((out / "predictions.json").read_bytes())) == 9


def test_stream_bounded_at_task_limit(tmp_path, monkeypatch):
    import tracemalloc

    from gva import prediction_job

    def fixture(*_, emit):
        for index in range(4096):
            emit({"ms": index}, {"ms": index, "field": str(index) + "x" * 4096})
        return [], dict(frames=[], tasks_sha256="fixture")

    monkeypatch.setattr(prediction_job, "predict", fixture)
    tracemalloc.start()
    try:
        prediction_job._worker(tmp_path, None, tmp_path)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert not (tmp_path / "error").exists()
    assert (tmp_path / "trace").stat().st_size > 16 * 1024**2
    assert peak < 4 * 1024**2


def test_windows_snapshot(tmp_path):
    from gva.winlimit import snapshot

    inbox = tmp_path / "in"
    inbox.mkdir()
    (inbox / "tasks.json").write_bytes(b"[]")
    snapshot(inbox, tmp_path / "copy")
    assert (tmp_path / "copy/tasks.json").read_bytes() == b"[]"
    (inbox / "truth.json").write_bytes(b"private fixture")
    with pytest.raises(ValueError, match="范围"):
        snapshot(inbox, tmp_path / "refuse")
    assert not (tmp_path / "refuse/truth.json").exists()


def test_publish_without_staging_permissions(tmp_path):
    from gva.prediction_job import fresh_output

    for invalid in (False, True):
        stage = tmp_path / str(invalid) / "stage"
        stage.mkdir(parents=True)
        (stage / "rows").write_bytes(b"[]")
        (stage / "trace").write_bytes(b"{}")
        if invalid:
            (stage / "extra").touch()
            with pytest.raises(ValueError, match="暂存结果异常"):
                fresh_output(stage)
        else:
            target = fresh_output(stage)
            assert (target / "rows").read_bytes() == b"[]"
            assert not (target / "rows").samefile(stage / "rows")


def _attempt_descendant(ready, result):
    import subprocess
    import sys

    if ready.wait(15):
        try:
            subprocess.run([sys.executable, "-c", "pass"], timeout=5, check=True)
        except (OSError, subprocess.CalledProcessError):
            result.value = 1


@pytest.mark.skipif(__import__("sys").platform != "win32", reason="Windows Job Object")
def test_job_denies_descendant():
    import multiprocessing as mp

    from gva.winjob import Budget

    ctx = mp.get_context("spawn")
    ready = ctx.Event()
    result = ctx.RawValue("b", 0)
    child = ctx.Process(target=_attempt_descendant, args=(ready, result))
    child.start()
    job = Budget(child.sentinel)
    try:
        ready.set()
        child.join(25)
        assert child.exitcode == 0 and result.value == 1
    finally:
        job.close()
        child.join(5)


def _abrupt_exit(*args):
    import os

    (args[2] / "rows").write_bytes(b"unfinished")
    os._exit(7)


def test_abrupt_exit_cleanup(tmp_path, monkeypatch):
    from gva import prediction_job

    monkeypatch.setattr(prediction_job, "_worker", _abrupt_exit)
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(ValueError, match="异常退出"):
        run_prediction(tmp_path, None, out, 30, None)
    assert list(tmp_path.iterdir()) == [out] and not list(out.iterdir())


def _unexpected_file(*args):
    for name in ("rows", "trace", "stale"):
        (args[2] / name).write_bytes(b"partial")


def test_extra_file_cleanup(tmp_path, monkeypatch):
    from gva import prediction_job

    monkeypatch.setattr(prediction_job, "_worker", _unexpected_file)
    out = tmp_path / "out"
    out.mkdir()
    sibling = tmp_path / "stale"
    sibling.write_bytes(b"keep")
    with pytest.raises(ValueError, match="暂存结果异常"):
        run_prediction(tmp_path, None, out, 30, None)
    assert set(tmp_path.iterdir()) == {out, sibling}
    assert sibling.read_bytes() == b"keep" and not list(out.iterdir())


def _native_scope(root):
    """在一次性子进程内测量 Qt 原生线程的实际权限，仅读写自制样本。"""
    import av
    from PySide6.QtCore import QThread

    from gva.winlimit import isolate

    stage = root / "stage"
    stage.mkdir()
    external = root / "denied.txt"
    canary = root / "outside-write"
    observations = []

    class Decoder(QThread):
        def run(self):
            with av.open(str(clip)) as container:
                observations.append(next(container.decode(video=0)).width)
            observations.append(external.read_bytes())
            canary.write_bytes(b"test")

    thread = Decoder()
    inbox = isolate(root / "inbox", stage)
    clip = inbox / (
        json.loads((inbox / "tasks.json").read_bytes())[0]["media_sha256"] + ".video"
    )
    with pytest.raises(PermissionError):
        canary.write_bytes(b"test")
    with pytest.raises(PermissionError):
        external.read_bytes()
    thread.start()
    assert thread.wait(20000)
    assert observations == [160, b"synthetic permission probe"]


@pytest.mark.skipif(__import__("sys").platform != "win32", reason="Windows 令牌范围")
def test_native_scope(tmp_path):
    import multiprocessing as mp

    manifest = make(tmp_path)
    tasks = tmp_path / "index"
    tasks.write_text(json.dumps(blind_tasks(manifest)))
    bind(tmp_path / "inbox", tasks)
    child = mp.get_context("spawn").Process(target=_native_scope, args=(tmp_path,))
    child.start()
    try:
        child.join(45)
        assert child.exitcode == 0
        assert (tmp_path / "outside-write").read_bytes() == b"test"
    finally:
        if child.is_alive():
            child.kill()
            child.join()
        child.close()
