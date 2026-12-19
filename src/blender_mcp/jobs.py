"""In-memory lifecycle manager for asynchronous background Blender executions."""

from __future__ import annotations

import json
import math
import threading
import time
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from blender_mcp.background import execute_background_code

MAX_JOBS = 64
MAX_ACTIVE_JOBS = 8


class _Job:
    def __init__(self, blend_file, code, blender_executable, timeout_seconds, require_opt_in):
        self.id = uuid.uuid4().hex
        self.blend_file = blend_file
        self.code = code
        self.blender_executable = blender_executable
        self.timeout_seconds = timeout_seconds
        self.require_opt_in = require_opt_in
        self.started_at = time.time()
        self.finished_at = None
        self.state = "running"
        self.progress = 0.0
        self.message = "Starting Blender process"
        self.result = None
        self.error = None
        self.process = None
        self.cancel_requested = False
        self.lock = threading.RLock()
        self.storage = TemporaryDirectory(prefix="blender-mcp-job-")
        self.progress_path = Path(self.storage.name) / "progress.json"


class BackgroundJobManager:
    """Track jobs for the lifetime of the MCP server process."""

    def __init__(self):
        self._jobs: dict[str, _Job] = {}
        self._lock = threading.RLock()

    def start(
        self,
        blend_file,
        code,
        blender_executable=None,
        timeout_seconds=120,
        *,
        _require_opt_in=True,
    ):
        job = _Job(blend_file, code, blender_executable, timeout_seconds, _require_opt_in)
        with self._lock:
            active = sum(item.state == "running" for item in self._jobs.values())
            if active >= MAX_ACTIVE_JOBS:
                job.storage.cleanup()
                raise RuntimeError(f"At most {MAX_ACTIVE_JOBS} background Blender jobs may run at once.")
            self._prune_locked()
            self._jobs[job.id] = job
        thread = threading.Thread(target=self._run, args=(job,), name=f"blender-mcp-{job.id[:8]}", daemon=True)
        try:
            thread.start()
        except RuntimeError as exc:
            with job.lock:
                job.state = "failed"
                job.message = "Failed to start job worker"
                job.error = str(exc)[:4000]
                job.finished_at = time.time()
            job.storage.cleanup()
            raise RuntimeError(f"Could not start background Blender job: {exc}") from exc
        return {"job_id": job.id, "state": "running"}

    def _prune_locked(self):
        completed = [job for job in self._jobs.values() if job.state != "running"]
        while len(self._jobs) >= MAX_JOBS and completed:
            oldest = min(completed, key=lambda item: item.finished_at or item.started_at)
            self._jobs.pop(oldest.id, None)
            oldest.storage.cleanup()
            completed.remove(oldest)

    def _run(self, job):
        def process_started(process):
            with job.lock:
                job.process = process
                if job.cancel_requested:
                    try:
                        process.kill()
                    except OSError:
                        # Blender can exit just before a pending cancellation is applied.
                        pass

        try:
            options = {
                "_process_started": process_started,
                "_progress_path": str(job.progress_path),
            }
            if not job.require_opt_in:
                options["_require_opt_in"] = False
            result = execute_background_code(
                job.blend_file,
                job.code,
                job.blender_executable,
                job.timeout_seconds,
                **options,
            )
            with job.lock:
                if job.cancel_requested:
                    job.state = "cancelled"
                    job.message = "Cancelled"
                else:
                    job.state = "completed"
                    job.progress = 1.0
                    job.message = "Completed"
                    job.result = result
        except Exception as exc:
            with job.lock:
                if job.cancel_requested:
                    job.state = "cancelled"
                    job.message = "Cancelled"
                else:
                    job.state = "failed"
                    job.error = str(exc)[:4000]
                    job.message = "Failed"
        finally:
            with job.lock:
                job.process = None
                job.finished_at = time.time()
            job.storage.cleanup()

    def status(self, job_id):
        job = self._get(job_id)
        with job.lock:
            if job.state == "running":
                try:
                    progress = json.loads(job.progress_path.read_text(encoding="utf-8"))
                    if isinstance(progress, dict):
                        fraction = progress.get("progress")
                        if (
                            isinstance(fraction, (int, float))
                            and not isinstance(fraction, bool)
                            and (isinstance(fraction, int) or math.isfinite(fraction))
                        ):
                            job.progress = max(0.0, min(1.0, fraction))
                        message = progress.get("message")
                        if isinstance(message, str):
                            job.message = message[:1000]
                except (OSError, ValueError, TypeError):
                    pass
            response: dict[str, Any] = {
                "job_id": job.id,
                "state": job.state,
                "progress": job.progress,
                "message": job.message,
                "elapsed_seconds": round((job.finished_at or time.time()) - job.started_at, 2),
            }
            if job.result is not None:
                response["result"] = job.result
            if job.error:
                response["error"] = job.error
            return response

    def cancel(self, job_id):
        job = self._get(job_id)
        with job.lock:
            if job.state != "running":
                return {"job_id": job.id, "state": job.state, "cancelled": False}
            job.cancel_requested = True
            job.message = "Cancellation requested"
            if job.process is not None:
                try:
                    job.process.kill()
                except OSError:
                    # The process can exit between the status check and kill().
                    pass
            return {"job_id": job.id, "state": job.state, "cancelled": True}

    def _get(self, job_id):
        if not isinstance(job_id, str) or not job_id:
            raise ValueError("job_id must be a non-empty string.")
        with self._lock:
            job = self._jobs.get(job_id)
        if job is None:
            raise ValueError(f"Background Blender job not found: {job_id}")
        return job


background_jobs = BackgroundJobManager()
