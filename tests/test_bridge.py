"""Tests for the authenticated MCP-to-Blender bridge client."""

import json
import unittest
from unittest.mock import patch

from blender_mcp import bridge


class FakeConnection:
    """In-memory socket that generates a response from the request it receives."""

    def __init__(self, response_factory=None, raw_chunks=None):
        self.response_factory = response_factory
        self.raw_chunks = list(raw_chunks or [])
        self.sent = bytearray()
        self.timeout = None
        self.closed = False
        self._pending = bytearray()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.closed = True

    def settimeout(self, timeout):
        self.timeout = timeout

    def sendall(self, data):
        self.sent.extend(data)
        if self.response_factory is not None:
            request = json.loads(bytes(self.sent).decode("utf-8").strip())
            response = self.response_factory(request)
            if isinstance(response, bytes):
                self._pending.extend(response)
            else:
                self._pending.extend(
                    (json.dumps(response, separators=(",", ":")) + "\n").encode("utf-8")
                )

    def recv(self, size):
        if self._pending:
            chunk = bytes(self._pending[:size])
            del self._pending[:size]
            return chunk
        if self.raw_chunks:
            return self.raw_chunks.pop(0)
        return b""


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.settings = {
            "host": "127.0.0.1",
            "port": 9876,
            "connect_timeout_seconds": 5,
            "response_timeout_seconds": 10,
            "retry_attempts": 0,
            "auth_token": "a" * 40,
        }
        self.settings_patch = patch.object(bridge, "load_settings", side_effect=lambda: dict(self.settings))
        self.settings_patch.start()
        self.addCleanup(self.settings_patch.stop)

    def test_missing_or_short_token_fails_before_connecting(self):
        for token in ("", "too-short", None):
            with self.subTest(token=token):
                self.settings["auth_token"] = token
                with patch.object(bridge.socket, "create_connection") as create:
                    with self.assertRaisesRegex(bridge.BlenderBridgeError, "authentication token"):
                        bridge.request("scene_summary")
                create.assert_not_called()

    def test_successful_request_sends_authenticated_payload_and_returns_result(self):
        def respond(request):
            self.assertEqual(request["method"], "move_object")
            self.assertEqual(request["params"], {"name": "Cube", "location": [1, 2, 3]})
            self.assertEqual(request["token"], "a" * 40)
            self.assertIsInstance(request["id"], str)
            self.assertTrue(request["id"])
            return {"id": request["id"], "result": {"moved": True}}

        connection = FakeConnection(respond)
        with patch.object(bridge, "_connect", return_value=connection) as connect:
            result = bridge.request("move_object", {"name": "Cube", "location": [1, 2, 3]})

        self.assertEqual(result, {"moved": True})
        connect.assert_called_once_with("127.0.0.1", 9876, 5, 0)
        self.assertEqual(connection.timeout, 10)
        self.assertTrue(connection.closed)
        self.assertTrue(bytes(connection.sent).endswith(b"\n"))
        self.assertEqual(connection.sent.count(b"\n"), 1)

    def test_auth_rejection_maps_to_actionable_message(self):
        connection = FakeConnection(
            lambda request: {"id": request["id"], "error": "PermissionError: Authentication failed."}
        )
        with patch.object(bridge, "_connect", return_value=connection):
            with self.assertRaisesRegex(bridge.BlenderBridgeError, "rejected the bridge authentication token"):
                bridge.request("scene_summary")

    def test_other_errors_are_propagated(self):
        connection = FakeConnection(
            lambda request: {"id": request["id"], "error": "ValueError: No object named 'Missing'"}
        )
        with patch.object(bridge, "_connect", return_value=connection):
            with self.assertRaisesRegex(bridge.BlenderBridgeError, "No object named 'Missing'"):
                bridge.request("object_details", {"name": "Missing"})

    def test_response_id_must_match_request(self):
        for response in (
            {"id": "wrong", "result": {}},
            {"result": {}},
        ):
            with self.subTest(response=response):
                connection = FakeConnection(lambda _request, response=response: response)
                with patch.object(bridge, "_connect", return_value=connection):
                    with self.assertRaisesRegex(bridge.BlenderBridgeError, "wrong request ID"):
                        bridge.request("scene_summary")

    def test_malformed_non_object_and_closed_responses_are_rejected(self):
        invalid_json = FakeConnection(raw_chunks=[b"not json\n"])
        with patch.object(bridge, "_connect", return_value=invalid_json):
            with self.assertRaisesRegex(bridge.BlenderBridgeError, "invalid JSON"):
                bridge.request("scene_summary")

        not_object = FakeConnection(raw_chunks=[b"[]\n"])
        with patch.object(bridge, "_connect", return_value=not_object):
            with self.assertRaisesRegex(bridge.BlenderBridgeError, "malformed response"):
                bridge.request("scene_summary")

        closed = FakeConnection(raw_chunks=[b""])
        with patch.object(bridge, "_connect", return_value=closed):
            with self.assertRaisesRegex(bridge.BlenderBridgeError, "closed the connection"):
                bridge.request("scene_summary")

    def test_oversized_response_is_rejected(self):
        oversized = FakeConnection(raw_chunks=[b"x" * 1_000_001])
        with patch.object(bridge, "_connect", return_value=oversized):
            with self.assertRaisesRegex(bridge.BlenderBridgeError, "1 MB limit"):
                bridge.request("scene_summary")

    def test_connection_errors_are_wrapped(self):
        with patch.object(bridge.socket, "create_connection", side_effect=OSError("refused")):
            with self.assertRaisesRegex(bridge.BlenderBridgeError, "Could not reach Blender at 127.0.0.1:9876"):
                bridge.request("scene_summary")

    def test_connect_retries_transient_errors(self):
        connection = FakeConnection(lambda request: {"id": request["id"], "result": "ok"})
        attempts = [ConnectionRefusedError("not ready"), connection]
        with patch.object(bridge.socket, "create_connection", side_effect=attempts) as create:
            with patch.object(bridge.time, "sleep") as sleep:
                result = bridge._connect("127.0.0.1", 9876, 5, 2)
        self.assertIs(result, connection)
        self.assertEqual(create.call_count, 2)
        sleep.assert_called_once_with(0.15)

    def test_connect_does_not_retry_non_transient_errors(self):
        with patch.object(bridge.socket, "create_connection", side_effect=OSError("network down")) as create:
            with self.assertRaisesRegex(OSError, "network down"):
                bridge._connect("127.0.0.1", 9876, 5, 3)
        self.assertEqual(create.call_count, 1)

    def test_connect_raises_after_exhausting_retries(self):
        with patch.object(bridge.socket, "create_connection", side_effect=ConnectionRefusedError("refused")) as create:
            with patch.object(bridge.time, "sleep") as sleep:
                with self.assertRaises(ConnectionRefusedError):
                    bridge._connect("127.0.0.1", 9876, 5, 2)
        self.assertEqual(create.call_count, 3)
        self.assertEqual(sleep.call_count, 2)


if __name__ == "__main__":
    unittest.main()
