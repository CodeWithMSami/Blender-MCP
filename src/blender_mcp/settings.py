"""Shared MCP settings used by the server and Blender add-on."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

DEFAULT_SETTINGS: dict[str, Any] = {
    "auto_run": True,
    "keep_alive": True,
    "allow_python_execution": False,
    "allow_background_python": False,
    "host": "127.0.0.1",
    "port": 9876,
    "auth_token": "",
    "connect_timeout_seconds": 15,
    "response_timeout_seconds": 30,
    "main_thread_timeout_seconds": 25,
    "retry_attempts": 1,
}


def settings_path() -> Path:
    """Return the shared, version-independent user settings file path."""
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "blender_mcp_bridge" / "mcp-settings.json"


def _bounded_int(value: Any, minimum: int, maximum: int) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    if minimum <= value <= maximum:
        return value
    return None


def load_settings() -> dict[str, Any]:
    """Load shared settings, falling back to safe defaults on invalid files."""
    loaded = dict(DEFAULT_SETTINGS)
    try:
        saved = json.loads(settings_path().read_text(encoding="utf-8"))
        if isinstance(saved, dict):
            for key in ("auto_run", "keep_alive", "allow_python_execution", "allow_background_python"):
                value = saved.get(key)
                if isinstance(value, bool):
                    loaded[key] = value

            host = saved.get("host")
            if isinstance(host, str) and host.strip() and len(host.strip()) <= 255:
                loaded["host"] = host.strip()

            port = _bounded_int(saved.get("port"), 1, 65535)
            if port is not None:
                loaded["port"] = port

            token = saved.get("auth_token")
            if isinstance(token, str) and 16 <= len(token) <= 512:
                loaded["auth_token"] = token

            connect_timeout = _bounded_int(saved.get("connect_timeout_seconds"), 1, 300)
            if connect_timeout is not None:
                loaded["connect_timeout_seconds"] = connect_timeout

            response_timeout = _bounded_int(saved.get("response_timeout_seconds"), 1, 3600)
            if response_timeout is not None:
                loaded["response_timeout_seconds"] = response_timeout

            main_timeout = _bounded_int(saved.get("main_thread_timeout_seconds"), 1, 3600)
            if main_timeout is not None:
                loaded["main_thread_timeout_seconds"] = main_timeout

            retries = _bounded_int(saved.get("retry_attempts"), 0, 5)
            if retries is not None:
                loaded["retry_attempts"] = retries
    except (OSError, ValueError, TypeError):
        pass
    return loaded
