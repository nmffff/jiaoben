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
        prediction_job, "predict", lambda *_: ([{"field": "a" * 100}], {})
    )
    prediction_job._worker(tmp_path, None, tmp_path)
    assert "预算" in (tmp_path / "error").read_text(encoding="utf8")
    assert not (tmp_path / "predictions.json").exists()
