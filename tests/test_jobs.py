"""Tests for the asynchronous Blender job lifecycle."""

import json
import threading
import time
import unittest
from unittest.mock import patch

from blender_mcp.jobs import BackgroundJobManager


class BackgroundJobTests(unittest.TestCase):
    def test_progress_polling_and_completion(self):
        manager = BackgroundJobManager()
        entered = threading.Event()
        finish = threading.Event()

        def execute(_blend, _code, _executable, _timeout, _process_started, _progress_path):
            entered.set()
            while not finish.wait(0.01):
                pass
            return {"result": 42}

        with patch("blender_mcp.jobs.execute_background_code", side_effect=execute):
            started = manager.start("scene.blend", "mcp_progress(0.5, 'half')")
            self.assertTrue(entered.wait(1))
            job = manager._get(started["job_id"])
            job.progress_path.write_text(json.dumps({"progress": 0.5, "message": "half"}))
            status = manager.status(job.id)
            self.assertEqual((status["progress"], status["message"]), (0.5, "half"))
            job.progress_path.write_text("[]", encoding="utf-8")
            self.assertEqual(manager.status(job.id)["progress"], 0.5)
            finish.set()
            for _ in range(100):
                status = manager.status(job.id)
                if status["state"] == "completed":
                    break
                time.sleep(0.01)

        self.assertEqual(status["state"], "completed")
        self.assertEqual(status["result"], {"result": 42})

    def test_cancel_kills_running_process_and_reports_cancelled(self):
        manager = BackgroundJobManager()
        entered = threading.Event()
        killed = threading.Event()

        class Process:
            def kill(self):
                killed.set()

        process = Process()

        def execute(_blend, _code, _executable, _timeout, _process_started, _progress_path):
            _process_started(process)
            entered.set()
            killed.wait(1)
            raise RuntimeError("process stopped")

        with patch("blender_mcp.jobs.execute_background_code", side_effect=execute):
            started = manager.start("scene.blend", "pass")
            self.assertTrue(entered.wait(1))
            response = manager.cancel(started["job_id"])
            self.assertTrue(response["cancelled"])
            self.assertTrue(killed.wait(1))
            for _ in range(100):
                status = manager.status(started["job_id"])
                if status["state"] == "cancelled":
                    break
                time.sleep(0.01)

        self.assertEqual(status["state"], "cancelled")

    def test_unknown_job_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "not found"):
            BackgroundJobManager().status("missing")
        manager = BackgroundJobManager()
        for invalid in ("", None, 123):
            with self.subTest(job_id=invalid):
                with self.assertRaisesRegex(ValueError, "non-empty string"):
                    manager.status(invalid)

    def test_failed_job_records_bounded_error(self):
        manager = BackgroundJobManager()
        with patch(
            "blender_mcp.jobs.execute_background_code",
            side_effect=RuntimeError("boom " + "x" * 5000),
        ):
            started = manager.start("scene.blend", "pass")
            for _ in range(100):
                status = manager.status(started["job_id"])
                if status["state"] != "running":
                    break
                time.sleep(0.01)

        self.assertEqual(status["state"], "failed")
        self.assertEqual(status["message"], "Failed")
        self.assertEqual(len(status["error"]), 4000)
        self.assertTrue(status["error"].startswith("boom "))

    def test_opt_in_requirement_is_forwarded_to_execution(self):
        calls = []

        def execute(_blend, _code, _executable, _timeout, **options):
            calls.append(options)
            return {"result": None}

        manager = BackgroundJobManager()
        with patch("blender_mcp.jobs.execute_background_code", side_effect=execute):
            first = manager.start("scene.blend", "pass")
            second = manager.start("scene.blend", "pass", _require_opt_in=False)
            for job_id in (first["job_id"], second["job_id"]):
                for _ in range(100):
                    job = manager._get(job_id)
                    with job.lock:
                        finished = job.finished_at is not None
                    if finished:
                        break
                    time.sleep(0.01)

        self.assertNotIn("_require_opt_in", calls[0])
        self.assertIs(calls[1]["_require_opt_in"], False)

    def test_active_job_limit_is_enforced(self):
        manager = BackgroundJobManager()
        entered = threading.Event()
        finish = threading.Event()

        def execute(*_args, **_kwargs):
            entered.set()
            finish.wait(1)
            return {"result": None}

        with patch("blender_mcp.jobs.execute_background_code", side_effect=execute):
            with patch("blender_mcp.jobs.MAX_ACTIVE_JOBS", 1):
                first = manager.start("scene.blend", "pass")
                self.assertTrue(entered.wait(1))
                with self.assertRaisesRegex(RuntimeError, "At most 1 background"):
                    manager.start("scene.blend", "pass")
                finish.set()
                for _ in range(100):
                    if manager.status(first["job_id"])["state"] != "running":
                        break
                    time.sleep(0.01)
        self.assertEqual(manager.status(first["job_id"])["state"], "completed")

    def test_cancel_is_idempotent_for_finished_jobs_and_handles_pre_start_cancel(self):
        manager = BackgroundJobManager()
        with patch("blender_mcp.jobs.execute_background_code", return_value={"result": None}):
            started = manager.start("scene.blend", "pass")
            for _ in range(100):
                if manager.status(started["job_id"])["state"] == "completed":
                    break
                time.sleep(0.01)
            response = manager.cancel(started["job_id"])
        self.assertEqual(response, {"job_id": started["job_id"], "state": "completed", "cancelled": False})

        entered = threading.Event()
        release = threading.Event()
        killed = threading.Event()

        class Process:
            def kill(self):
                killed.set()

        process = Process()

        def execute(_blend, _code, _executable, _timeout, _process_started, _progress_path):
            entered.set()
            while not release.wait(0.01):
                pass
            _process_started(process)
            return {"result": None}

        manager = BackgroundJobManager()
        with patch("blender_mcp.jobs.execute_background_code", side_effect=execute):
            started = manager.start("scene.blend", "pass")
            self.assertTrue(entered.wait(1))
            self.assertTrue(manager.cancel(started["job_id"])["cancelled"])
            release.set()
            self.assertTrue(killed.wait(1))
            for _ in range(100):
                if manager.status(started["job_id"])["state"] != "running":
                    break
                time.sleep(0.01)
        self.assertEqual(manager.status(started["job_id"])["state"], "cancelled")

    def test_oldest_completed_jobs_are_pruned(self):
        manager = BackgroundJobManager()
        with patch("blender_mcp.jobs.execute_background_code", return_value={"result": None}):
            with patch("blender_mcp.jobs.MAX_JOBS", 2):
                started_ids = []
                for _ in range(3):
                    started_ids.append(manager.start("scene.blend", "pass")["job_id"])
                    job = manager._get(started_ids[-1])
                    for _ in range(100):
                        with job.lock:
                            finished = job.finished_at is not None
                        if finished:
                            break
                        time.sleep(0.01)
        self.assertEqual(len(manager._jobs), 2)
        self.assertNotIn(started_ids[0], manager._jobs)
        with self.assertRaisesRegex(ValueError, "not found"):
            manager.status(started_ids[0])

    def test_worker_start_failure_does_not_leave_a_running_job(self):
        manager = BackgroundJobManager()
        with patch("blender_mcp.jobs.threading.Thread.start", side_effect=RuntimeError("thread limit")):
            with self.assertRaisesRegex(RuntimeError, "Could not start background Blender job"):
                manager.start("scene.blend", "pass")
        job = next(iter(manager._jobs.values()))
        self.assertEqual(job.state, "failed")
        self.assertIsNotNone(job.finished_at)


if __name__ == "__main__":
    unittest.main()
