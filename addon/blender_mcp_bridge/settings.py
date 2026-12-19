"""Persisted add-on settings and process-local runtime state."""

import json
import os
import secrets
import sys

import bpy


DEFAULT_SETTINGS = {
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
SETTINGS = dict(DEFAULT_SETTINGS)
STATE = {
    "desired_running": False,
    "status": "Stopped",
    "error": "",
    "loading_settings": False,
    "next_retry": 0.0,
}
settings_path = ""


def _valid_int(value, minimum, maximum):
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    if minimum <= value <= maximum:
        return value
    return None


def load_settings():
    """Load persisted settings, filling new keys with safe defaults."""
    global settings_path
    settings_dir = _shared_settings_dir()
    os.makedirs(settings_dir, exist_ok=True)
    try:
        os.chmod(settings_dir, 0o700)
    except OSError:
        pass
    settings_path = os.path.join(settings_dir, "mcp-settings.json")

    loaded = dict(DEFAULT_SETTINGS)
    legacy_path = os.path.join(
        bpy.utils.user_resource("CONFIG"), "blender_mcp_bridge", "mcp-settings.json"
    )
    try:
        source_path = settings_path if os.path.isfile(settings_path) else legacy_path
        with open(source_path, "r", encoding="utf-8") as file:
            saved = json.load(file)
        if isinstance(saved, dict):
            for key in ("auto_run", "keep_alive", "allow_python_execution", "allow_background_python"):
                if isinstance(saved.get(key), bool):
                    loaded[key] = saved[key]

            host = saved.get("host")
            if isinstance(host, str) and host.strip() and len(host.strip()) <= 255:
                loaded["host"] = host.strip()

            for key, minimum, maximum in (
                ("port", 1, 65535),
                ("connect_timeout_seconds", 1, 300),
                ("response_timeout_seconds", 1, 3600),
                ("main_thread_timeout_seconds", 1, 3600),
                ("retry_attempts", 0, 5),
            ):
                value = _valid_int(saved.get(key), minimum, maximum)
                if value is not None:
                    loaded[key] = value

            token = saved.get("auth_token")
            if isinstance(token, str) and 16 <= len(token) <= 512:
                loaded["auth_token"] = token
    except FileNotFoundError:
        pass
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        print(f"Blender MCP Bridge could not read settings: {exc}")

    if not loaded.get("auth_token"):
        loaded["auth_token"] = secrets.token_urlsafe(32)

    SETTINGS.clear()
    SETTINGS.update(loaded)
    save_settings()
    return dict(SETTINGS)


def _shared_settings_dir():
    """Return a version-independent directory shared with the MCP server."""
    if os.name == "nt":
        base = os.environ.get("APPDATA", os.path.join(os.path.expanduser("~"), "AppData", "Roaming"))
    elif sys.platform == "darwin":
        base = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME", os.path.join(os.path.expanduser("~"), ".config"))
    return os.path.join(base, "blender_mcp_bridge")


def save_settings():
    """Atomically save the add-on's user preferences and local auth token."""
    if not settings_path:
        return
    temporary_path = settings_path + ".tmp"
    try:
        try:
            os.unlink(temporary_path)
        except FileNotFoundError:
            pass
        descriptor = os.open(temporary_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            json.dump(SETTINGS, file, indent=2, sort_keys=True)
            file.write("\n")
        os.replace(temporary_path, settings_path)
        try:
            os.chmod(settings_path, 0o600)
        except OSError:
            pass
    except OSError as exc:
        STATE["error"] = f"Could not save settings: {exc}"
        print(f"Blender MCP Bridge: {STATE['error']}")
