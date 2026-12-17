"""Small request/reply client for the Blender add-on's loopback socket."""

from __future__ import annotations

import json
import socket
import uuid
from typing import Any


class BlenderBridgeError(RuntimeError):
    """Raised when Blender is unavailable or rejects a bridge request."""


def request(method: str, params: dict[str, Any] | None = None) -> Any:
    """Send one JSON-line request to the add-on running in Blender."""
    request_id = uuid.uuid4().hex
    payload = {
        "id": request_id,
        "method": method,
        "params": params or {},
    }

    try:
        with socket.create_connection(("127.0.0.1", 9876), timeout=15) as conn:
            conn.settimeout(20)
            conn.sendall((json.dumps(payload, separators=(",", ":")) + "\n").encode())
            chunks = bytearray()
            while not chunks.endswith(b"\n"):
                block = conn.recv(65536)
                if not block:
                    raise BlenderBridgeError("Blender closed the connection without a response.")
                chunks.extend(block)
                if len(chunks) > 1_000_000:
                    raise BlenderBridgeError("Blender response exceeded the 1 MB limit.")
    except (OSError, TimeoutError) as exc:
        raise BlenderBridgeError(
            "Could not reach Blender at 127.0.0.1:9876. Enable the Blender MCP Bridge add-on "
            "and make sure Blender is open."
        ) from exc

    try:
        response = json.loads(chunks)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise BlenderBridgeError("Blender returned an invalid JSON response.") from exc

    if response.get("id") != request_id:
        raise BlenderBridgeError("Blender returned a response with the wrong request ID.")
    if "error" in response:
        raise BlenderBridgeError(str(response["error"]))
    return response.get("result")
