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
