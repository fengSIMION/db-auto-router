# -*- coding: utf-8 -*-
"""Background job manager tests."""
import threading
import time

from db_auto_router import jobs


def test_submit_job_success_and_result():
    def work(cancel_event, progress_cb):
        progress_cb(1, 2)
        progress_cb(2, 2, final=True)
        return {"rows": 2}

    job_id = jobs.submit_job("test", work)
    deadline = time.time() + 5
    while time.time() < deadline:
        item = jobs.get_job(job_id)
        if item["status"] == "succeeded":
            break
        time.sleep(0.01)

    item = jobs.get_job(job_id)
    assert item["status"] == "succeeded"
    assert item["result"] == {"rows": 2}
    assert item["progress_current"] == 2
    assert item["progress_total"] == 2


def test_cancel_job_sets_event_and_status():
    started = threading.Event()

    def work(cancel_event, progress_cb):
        started.set()
        cancel_event.wait(5)
        raise jobs.JobCancelled("cancelled by test")

    job_id = jobs.submit_job("test", work)
    assert started.wait(2)
    assert jobs.cancel_job(job_id) is True

    deadline = time.time() + 5
    while time.time() < deadline:
        item = jobs.get_job(job_id)
        if item["status"] == "cancelled":
            break
        time.sleep(0.01)
    assert jobs.get_job(job_id)["status"] == "cancelled"


def test_failed_job_records_error():
    def work(cancel_event, progress_cb):
        raise RuntimeError("boom")

    job_id = jobs.submit_job("test", work)
    deadline = time.time() + 5
    while time.time() < deadline:
        item = jobs.get_job(job_id)
        if item["status"] == "failed":
            break
        time.sleep(0.01)
    item = jobs.get_job(job_id)
    assert item["status"] == "failed"
    assert "boom" in item["error"]


def test_list_jobs_and_missing_job():
    job_id = jobs.submit_job("test", lambda cancel_event, progress_cb: "ok")
    deadline = time.time() + 5
    while time.time() < deadline and jobs.get_job(job_id)["status"] == "queued":
        time.sleep(0.01)
    assert any(item["job_id"] == job_id for item in jobs.list_jobs())
    assert jobs.get_job("missing") is None
    assert jobs.cancel_job("missing") is False
