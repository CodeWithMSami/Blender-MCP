"""Validation and JSON-line framing for local MCP-to-Blender messages."""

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
    if not isinstance(request_id, str) or not request_id:
        raise ValueError("Request id must be a non-empty string.")
    if not isinstance(method, str) or not method:
        raise ValueError("Request method must be a non-empty string.")
    if not isinstance(params, dict):
        raise ValueError("Request params must be a JSON object.")
    return request_id, method, params


def encode_response(request_id, result=None, error=None):
    response = {"id": request_id}
    if error is not None:
        response["error"] = str(error)
    else:
        response["result"] = result
    return (json.dumps(response, separators=(",", ":")) + "\n").encode("utf-8")
