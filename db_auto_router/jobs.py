# -*- coding: utf-8 -*-
"""In-process background job registry with progress and cancellation."""
from __future__ import annotations

import threading
import time
import uuid
from datetime import datetime

_MAX_JOBS = 200
_JOBS = {}
_CANCEL_EVENTS = {}
_LOCK = threading.RLock()


class JobCancelled(RuntimeError):
    """Raised by workers when their cancellation event is set."""


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _prune_locked():
    if len(_JOBS) <= _MAX_JOBS:
        return
    finished = [item for item in _JOBS.values() if item["status"] in ("succeeded", "failed", "cancelled")]
    finished.sort(key=lambda item: item.get("finished_at") or "")
    for item in finished[: len(_JOBS) - _MAX_JOBS]:
        _JOBS.pop(item["job_id"], None)
        _CANCEL_EVENTS.pop(item["job_id"], None)


def submit_job(kind: str, fn, *args, **kwargs) -> str:
    job_id = uuid.uuid4().hex
    cancel_event = threading.Event()
    item = {
        "job_id": job_id,
        "kind": kind,
        "status": "queued",
        "created_at": _now(),
        "started_at": None,
        "finished_at": None,
        "progress_current": 0,
        "progress_total": None,
        "message": "queued",
        "result": None,
        "error": None,
    }
    with _LOCK:
        _prune_locked()
        _JOBS[job_id] = item
        _CANCEL_EVENTS[job_id] = cancel_event

    def progress_cb(current=None, total=None, final=False, message=None):
        with _LOCK:
            job = _JOBS.get(job_id)
            if not job:
                return
            if current is not None:
                job["progress_current"] = current
            if total is not None:
                job["progress_total"] = total
            if message:
                job["message"] = message
            elif final:
                job["message"] = "completed"
            else:
                job["message"] = "running"

    def runner():
        with _LOCK:
            job = _JOBS.get(job_id)
            if job:
                job["status"] = "running"
                job["started_at"] = _now()
                job["message"] = "running"
        try:
            result = fn(*args, cancel_event=cancel_event, progress_cb=progress_cb, **kwargs)
        except JobCancelled as exc:
            with _LOCK:
                job = _JOBS.get(job_id)
                if job:
                    job["status"] = "cancelled"
                    job["message"] = str(exc) or "cancelled"
                    job["finished_at"] = _now()
                _CANCEL_EVENTS.pop(job_id, None)
            return
        except Exception as exc:
            with _LOCK:
                job = _JOBS.get(job_id)
                if job:
                    job["status"] = "failed"
                    job["error"] = f"{type(exc).__name__}: {exc}"
                    job["message"] = "failed"
                    job["finished_at"] = _now()
                _CANCEL_EVENTS.pop(job_id, None)
            return
        with _LOCK:
            job = _JOBS.get(job_id)
            if job:
                job["status"] = "succeeded"
                job["result"] = result
                job["message"] = "succeeded"
                job["finished_at"] = _now()
            _CANCEL_EVENTS.pop(job_id, None)

    threading.Thread(target=runner, name=f"datapilot-job-{kind}", daemon=True).start()
    return job_id


def get_job(job_id: str):
    with _LOCK:
        item = _JOBS.get(job_id)
        return dict(item) if item else None


def list_jobs():
    with _LOCK:
        return [dict(item) for item in sorted(_JOBS.values(), key=lambda x: x["created_at"], reverse=True)]


def cancel_job(job_id: str) -> bool:
    with _LOCK:
        item = _JOBS.get(job_id)
        if not item or item["status"] not in ("queued", "running"):
            return False
        item["message"] = "cancelling"
        event = _CANCEL_EVENTS.get(job_id)
        if event is not None:
            event.set()
    return True
