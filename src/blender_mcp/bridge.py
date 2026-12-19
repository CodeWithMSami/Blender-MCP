"""Small authenticated request/reply client for the Blender add-on's loopback socket."""

from __future__ import annotations

import json
import socket
import time
import uuid
from typing import Any

from blender_mcp.settings import load_settings, settings_path


class BlenderBridgeError(RuntimeError):
    """Raised when Blender is unavailable or rejects a bridge request."""


def _connect(host: str, port: int, timeout: int, retries: int) -> socket.socket:
    attempts = max(0, retries) + 1
    last_error: OSError | None = None
    for attempt in range(attempts):
        try:
            return socket.create_connection((host, port), timeout=timeout)
        except OSError as exc:
            last_error = exc
            if attempt + 1 < attempts and isinstance(exc, (ConnectionRefusedError, TimeoutError)):
                time.sleep(0.15)
                continue
            raise last_error
    raise last_error if last_error is not None else OSError("Unable to connect to Blender.")


def request(method: str, params: dict[str, Any] | None = None) -> Any:
    """Send one authenticated JSON-line request to the add-on running in Blender."""
    settings = load_settings()
    host = str(settings.get("host", "127.0.0.1"))
    port = int(settings.get("port", 9876))
    connect_timeout = int(settings.get("connect_timeout_seconds", 15))
    response_timeout = int(settings.get("response_timeout_seconds", 30))
    retries = int(settings.get("retry_attempts", 1))
    auth_token = settings.get("auth_token", "")
    if not isinstance(auth_token, str) or len(auth_token) < 16:
        raise BlenderBridgeError(
            "No bridge authentication token is configured. Enable the Blender MCP Bridge add-on "
            f"once so it generates a shared token in {settings_path()}, then retry."
        )

    request_id = uuid.uuid4().hex
    payload = {
        "id": request_id,
        "method": method,
        "params": params or {},
        "token": auth_token if isinstance(auth_token, str) else "",
    }

    try:
        conn = _connect(host, port, connect_timeout, retries)
        with conn:
            conn.settimeout(response_timeout)
            conn.sendall((json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8"))
            chunks = bytearray()
            while not chunks.endswith(b"\n"):
                block = conn.recv(65536)
                if not block:
                    raise BlenderBridgeError("Blender closed the connection without a response.")
                chunks.extend(block)
                if len(chunks) > 1_000_000:
                    raise BlenderBridgeError("Blender response exceeded the 1 MB limit.")
    except BlenderBridgeError:
        raise
    except (OSError, TimeoutError) as exc:
        raise BlenderBridgeError(
            f"Could not reach Blender at {host}:{port}. Enable the Blender MCP Bridge add-on "
            "and make sure Blender is open."
        ) from exc

    try:
        response = json.loads(chunks)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise BlenderBridgeError("Blender returned an invalid JSON response.") from exc

    if not isinstance(response, dict):
        raise BlenderBridgeError("Blender returned a malformed response.")
    if response.get("id") != request_id:
        raise BlenderBridgeError("Blender returned a response with the wrong request ID.")
    if "error" in response:
        error_text = str(response["error"])
        if "Authentication failed" in error_text:
            raise BlenderBridgeError(
                "Blender rejected the bridge authentication token. Restart the Blender MCP Bridge "
                "add-on to refresh the shared token in mcp-settings.json, then retry."
            )
        raise BlenderBridgeError(error_text)
    return response.get("result")
