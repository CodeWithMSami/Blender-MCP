"""Tests for the add-on listener, authentication flow, and main-thread queue."""

import json
import queue
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from addon_test_utils import reset_addon_environment

import blender_mcp_bridge as addon
from blender_mcp_bridge import settings as addon_settings


def _request_bytes(request_id, method="scene_summary", params=None, token=""):
    return (
        json.dumps({
            "id": request_id,
            "method": method,
            "params": params or {},
            "token": token,
        })
        + "\n"
    ).encode("utf-8")


class _FakeConnection:
    def __init__(self, chunks):
        self.chunks = list(chunks)
        self.sent = bytearray()
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.closed = True

    def settimeout(self, _timeout):
        pass

    def recv(self, _size):
        return self.chunks.pop(0) if self.chunks else b""

    def sendall(self, data):
        self.sent.extend(data)

    def read_response(self):
        return json.loads(bytes(self.sent).decode("utf-8"))


class AddonListenerTests(unittest.TestCase):
    def setUp(self):
        reset_addon_environment()
        addon_settings.SETTINGS.update({
            "auth_token": "a" * 40,
            "main_thread_timeout_seconds": 5,
            "allow_python_execution": False,
        })
        addon.STATE.update({"desired_running": False, "status": "Stopped", "error": ""})
        addon._stopping.clear()
        addon._server_socket = None
        addon._server_thread = None
        while True:
            try:
                addon._jobs.get_nowait()
            except queue.Empty:
                break

    def _drain_jobs(self, done_event):
        def ticker():
            while not done_event.is_set():
                addon._manager_tick()
                time.sleep(0.005)

        thread = threading.Thread(target=ticker, daemon=True)
        thread.start()
        return thread

    def test_authenticated_request_runs_on_main_thread_and_returns_result(self):
        client, server = socket.socketpair()
        finish = threading.Event()
        ticker = self._drain_jobs(finish)
        worker = threading.Thread(target=addon._serve_client, args=(server,), daemon=True)
        worker.start()
        try:
            client.settimeout(5)
            client.sendall(_request_bytes("req-1", token="a" * 40))
            response = b""
            while not response.endswith(b"\n"):
                response += client.recv(65536)
        finally:
            finish.set()
            ticker.join(timeout=1)
            worker.join(timeout=5)
            client.close()
        payload = json.loads(response)
        self.assertEqual(payload["id"], "req-1")
        self.assertEqual(payload["result"]["scene"], "Scene")
        self.assertIn("object_count", payload["result"])

    def test_bad_token_is_rejected_without_dispatch(self):
        client, server = socket.socketpair()
        worker = threading.Thread(target=addon._serve_client, args=(server,), daemon=True)
        worker.start()
        try:
            client.settimeout(5)
            client.sendall(_request_bytes("req-2", token="b" * 40))
            response = b""
            while not response.endswith(b"\n"):
                response += client.recv(65536)
        finally:
            worker.join(timeout=5)
            client.close()
        payload = json.loads(response)
        self.assertEqual(payload["id"], "req-2")
        self.assertIn("Authentication failed", payload["error"])
        with self.assertRaises(queue.Empty):
            addon._jobs.get_nowait()

    def test_missing_token_is_rejected(self):
        client, server = socket.socketpair()
        worker = threading.Thread(target=addon._serve_client, args=(server,), daemon=True)
        worker.start()
        try:
            client.settimeout(5)
            client.sendall(_request_bytes("req-3"))
            response = client.recv(65536)
        finally:
            worker.join(timeout=5)
            client.close()
        self.assertIn("Authentication failed", json.loads(response)["error"])

    def test_malformed_request_returns_error_response(self):
        connection = _FakeConnection([b"not-json\n"])
        addon._serve_client(connection)
        payload = connection.read_response()
        self.assertIsNone(payload["id"])
        self.assertIn("JSONDecodeError", payload["error"])
        self.assertTrue(connection.closed)

    def test_oversized_request_is_rejected(self):
        connection = _FakeConnection([b"x" * 600_000, b"x" * 600_000])
        addon._serve_client(connection)
        payload = connection.read_response()
        self.assertIn("1 MB protocol limit", payload["error"])

    def test_closed_connection_without_request_produces_no_response(self):
        connection = _FakeConnection([])
        addon._serve_client(connection)
        self.assertEqual(bytes(connection.sent), b"")
        self.assertTrue(connection.closed)

    def test_main_thread_timeout_returns_error(self):
        addon_settings.SETTINGS["main_thread_timeout_seconds"] = 0.05
        connection = _FakeConnection([_request_bytes("req-4", token="a" * 40)])
        addon._serve_client(connection)
        payload = connection.read_response()
        self.assertEqual(payload["id"], "req-4")
        self.assertIn("Timed out waiting for Blender's main thread", payload["error"])
        # The expired job is drained without running the handler.
        job = addon._jobs.get_nowait()
        job["expired"] = True
        addon._jobs.put(job)
        with patch.object(addon, "_handle") as handle:
            self.assertEqual(addon._manager_tick(), 0.1)
        handle.assert_not_called()
        self.assertIsNone(job["result"])
        self.assertTrue(job["done"].is_set())
        with self.assertRaises(queue.Empty):
            addon._jobs.get_nowait()

    def test_job_handler_error_is_returned_to_client(self):
        job = {"method": "not_a_method", "params": {}, "done": threading.Event(), "expired": False}
        addon._jobs.put(job)
        self.assertEqual(addon._manager_tick(), 0.1)
        self.assertIn("Unsupported bridge method", job["error"])
        self.assertTrue(job["done"].is_set())

    def test_serialization_failure_is_reported_to_client(self):
        def bad_handler(_method, _params):
            return {"bad": float("nan")}

        client, server = socket.socketpair()
        worker = threading.Thread(target=addon._serve_client, args=(server,), daemon=True)
        with patch.object(addon, "_handle", side_effect=bad_handler):
            finish = threading.Event()
            ticker = self._drain_jobs(finish)
            worker.start()
            try:
                client.settimeout(5)
                client.sendall(_request_bytes("req-5", token="a" * 40))
                response = b""
                while not response.endswith(b"\n"):
                    response += client.recv(65536)
            finally:
                finish.set()
                ticker.join(timeout=1)
                worker.join(timeout=5)
                client.close()
        payload = json.loads(response)
        self.assertEqual(payload["id"], "req-5")
        self.assertIn("SerializationError", payload["error"])


class AddonLifecycleTests(unittest.TestCase):
    def setUp(self):
        reset_addon_environment()
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.addon_settings = addon_settings
        self.patch = patch.object(
            addon_settings, "_shared_settings_dir", return_value=str(self.root / "blender_mcp_bridge")
        )
        self.patch.start()
        addon._settings_path = ""
        addon.STATE.update({"desired_running": False, "status": "Stopped", "error": ""})
        addon._stopping.clear()
        addon._server_socket = None
        addon._server_thread = None

    def tearDown(self):
        addon._stop_server()
        self.patch.stop()
        self.temporary_directory.cleanup()

    def test_start_and_stop_server_on_ephemeral_port_authenticates_requests(self):
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        probe.close()
        addon_settings.SETTINGS.update({"host": "127.0.0.1", "port": port, "auth_token": "c" * 40})

        addon._start_server()
        self.assertIn(f"127.0.0.1:{port}", addon.STATE["status"])
        self.assertTrue(addon._server_thread.is_alive())
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=5) as client:
                client.settimeout(5)
                client.sendall(_request_bytes("lifecycle-1", token="wrong-token-value-1234"))
                response = client.recv(65536)
            payload = json.loads(response)
            self.assertEqual(payload["id"], "lifecycle-1")
            self.assertIn("Authentication failed", payload["error"])
        finally:
            addon._stop_server()
        self.assertEqual(addon.STATE["status"], "Stopped")
        self.assertIsNone(addon._server_socket)

    def test_register_and_unregister_with_auto_run_disabled(self):
        config_dir = self.root / "blender_mcp_bridge"
        config_dir.mkdir(parents=True)
        (config_dir / "mcp-settings.json").write_text(
            json.dumps({"auto_run": False, "auth_token": "d" * 40}),
            encoding="utf-8",
        )
        with patch.object(addon, "_start_server") as start_server:
            addon.register()
        start_server.assert_not_called()
        self.assertFalse(addon.STATE["desired_running"])
        self.assertTrue(addon.bpy.app.timers.is_registered(addon._manager_tick))
        self.assertIn(addon.BLENDERMCP_AddonPreferences, addon.bpy.utils._registered)
        addon.unregister()
        self.assertFalse(addon.bpy.app.timers.is_registered(addon._manager_tick))
        self.assertNotIn(addon.BLENDERMCP_AddonPreferences, addon.bpy.utils._registered)

    def test_register_and_unregister_are_idempotent(self):
        with patch.object(addon, "_start_server"):
            addon.register()
            addon.register()
        addon.unregister()
        addon.unregister()
        self.assertFalse(addon.bpy.app.timers.is_registered(addon._manager_tick))
        self.assertFalse(addon.bpy.utils._registered)

    def test_preference_changes_are_validated_and_saved(self):
        prefs = SimpleNamespace(
            auto_run=False,
            keep_alive=False,
            allow_python_execution=True,
            allow_background_python=True,
            server_host="  127.0.0.2  ",
            server_port=70000,
            connect_timeout_seconds=7,
            response_timeout_seconds=11,
            main_thread_timeout_seconds=13,
            retry_attempts=3,
        )
        config_dir = self.root / "blender_mcp_bridge"
        config_dir.mkdir(parents=True)
        (config_dir / "mcp-settings.json").write_text(
            json.dumps({"auto_run": False, "auth_token": "d" * 40}),
            encoding="utf-8",
        )
        addon._load_settings()
        self.assertEqual(Path(addon._settings_path).parent, self.root / "blender_mcp_bridge")
        with patch.object(addon, "_start_server") as start_server:
            addon._preferences_changed(prefs, None)
        start_server.assert_not_called()
        self.assertEqual(addon_settings.SETTINGS["host"], "127.0.0.2")
        self.assertEqual(addon_settings.SETTINGS["port"], 9876)
        self.assertEqual(addon_settings.SETTINGS["connect_timeout_seconds"], 7)
        self.assertEqual(addon_settings.SETTINGS["retry_attempts"], 3)
        self.assertTrue(addon_settings.SETTINGS["allow_background_python"])
        saved = json.loads(Path(addon._settings_path).read_text(encoding="utf-8"))
        self.assertEqual(saved["host"], "127.0.0.2")
        self.assertEqual(saved["auth_token"], "d" * 40)
        self.assertTrue(saved["allow_python_execution"])

    def test_preference_change_with_loading_guard_is_ignored(self):
        addon_settings.STATE["loading_settings"] = True
        prefs = SimpleNamespace(
            auto_run=True,
            keep_alive=True,
            allow_python_execution=True,
            allow_background_python=True,
            server_host="127.0.0.2",
            server_port=1234,
        )
        with patch.object(addon, "_save_settings") as save:
            addon._preferences_changed(prefs, None)
        save.assert_not_called()
        self.assertEqual(addon_settings.SETTINGS["host"], "127.0.0.1")

    def test_operator_start_handles_bind_failure(self):
        operator = addon.BLENDERMCP_OT_start()
        reports = []
        operator.report = lambda _levels, message: reports.append(message)
        with patch.object(addon, "_start_server", side_effect=OSError("address in use")):
            result = operator.execute(SimpleNamespace())
        self.assertEqual(result, {"CANCELLED"})
        self.assertTrue(any("address in use" in message for message in reports))


if __name__ == "__main__":
    unittest.main()
