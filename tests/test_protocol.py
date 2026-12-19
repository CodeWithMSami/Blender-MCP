"""Tests for add-on request framing, authentication, and response encoding."""

import json
import sys
import unittest

from addon_test_utils import ADDON_ROOT

if str(ADDON_ROOT) not in sys.path:
    sys.path.insert(0, str(ADDON_ROOT))

from blender_mcp_bridge import protocol  # noqa: E402


class ProtocolTests(unittest.TestCase):
    def test_decode_request_returns_validated_fields(self):
        request_id, method, params, token = protocol.decode_request(
            json.dumps({
                "id": "request-1",
                "method": "scene_summary",
                "params": {"a": 1},
                "token": "x" * 32,
            }).encode("utf-8")
        )
        self.assertEqual(request_id, "request-1")
        self.assertEqual(method, "scene_summary")
        self.assertEqual(params, {"a": 1})
        self.assertEqual(token, "x" * 32)

    def test_decode_request_defaults_params_and_token(self):
        request_id, method, params, token = protocol.decode_request(
            b'{"id":"1","method":"blender_info"}'
        )
        self.assertEqual((request_id, method, params, token), ("1", "blender_info", {}, ""))

    def test_decode_request_rejects_invalid_payloads(self):
        invalid_payloads = [
            b"not json",
            b"[]",
            b'{"id":"","method":"x"}',
            b'{"id":"1","method":""}',
            b'{"id":1,"method":"x"}',
            b'{"id":"1","method":"x","params":[]}',
            b'{"id":"1","method":"x","token":123}',
        ]
        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                with self.assertRaises((ValueError, json.JSONDecodeError, TypeError)):
                    protocol.decode_request(payload)

    def test_decode_request_rejects_oversized_message(self):
        oversized = b"{" + b" " * (protocol.MAX_MESSAGE_BYTES + 1) + b"}"
        with self.assertRaisesRegex(ValueError, "1 MB"):
            protocol.decode_request(oversized)

    def test_verify_token_requires_exact_match_from_configured_token(self):
        token = "a" * 32
        self.assertTrue(protocol.verify_token(token, token))
        self.assertFalse(protocol.verify_token("a" * 31 + "b", token))
        self.assertFalse(protocol.verify_token("", token))
        self.assertFalse(protocol.verify_token(token, ""))
        self.assertFalse(protocol.verify_token(token, "short"))
        self.assertFalse(protocol.verify_token(None, token))
        self.assertFalse(protocol.verify_token(token, None))

    def test_encode_response_round_trips_result_and_error(self):
        encoded = protocol.encode_response("id-1", result={"ok": True})
        self.assertTrue(encoded.endswith(b"\n"))
        self.assertEqual(json.loads(encoded), {"id": "id-1", "result": {"ok": True}})

        encoded_error = protocol.encode_response("id-2", error="ValueError: bad")
        self.assertEqual(json.loads(encoded_error), {"id": "id-2", "error": "ValueError: bad"})

    def test_encode_response_rejects_non_finite_numbers(self):
        with self.assertRaises(ValueError):
            protocol.encode_response("id", result={"value": float("nan")})
        with self.assertRaises(ValueError):
            protocol.encode_response("id", result=[float("inf")])


if __name__ == "__main__":
    unittest.main()
