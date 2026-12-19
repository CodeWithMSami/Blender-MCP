"""Validation, authentication, and JSON-line framing for local MCP-to-Blender messages."""

import hmac
import json

MAX_MESSAGE_BYTES = 1_000_000


def decode_request(data):
    if len(data) > MAX_MESSAGE_BYTES:
        raise ValueError("Request exceeds the 1 MB protocol limit.")
    request = json.loads(data)
    if not isinstance(request, dict):
        raise ValueError("Request must be a JSON object.")
    request_id = request.get("id")
    method = request.get("method")
    params = request.get("params", {})
    token = request.get("token", "")
    if not isinstance(request_id, str) or not request_id:
        raise ValueError("Request id must be a non-empty string.")
    if not isinstance(method, str) or not method:
        raise ValueError("Request method must be a non-empty string.")
    if not isinstance(params, dict):
        raise ValueError("Request params must be a JSON object.")
    if not isinstance(token, str):
        raise ValueError("Request token must be a string.")
    return request_id, method, params, token


def verify_token(provided, expected):
    """Constant-time token verification for the local bridge."""
    if not isinstance(expected, str) or len(expected) < 16:
        return False
    if not isinstance(provided, str) or not provided:
        return False
    return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))


def encode_response(request_id, result=None, error=None):
    response = {"id": request_id}
    if error is not None:
        response["error"] = str(error)
    else:
        response["result"] = result
    return (
        json.dumps(response, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode("utf-8")
