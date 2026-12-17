"""Persisted add-on settings and process-local runtime state."""

import json
import os

import bpy


DEFAULT_SETTINGS = {
    "auto_run": True,
    "keep_alive": True,
    "allow_python_execution": False,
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


def load_settings():
    """Load persisted settings, filling new keys with safe defaults."""
    global settings_path
    config_dir = bpy.utils.user_resource("CONFIG")
    settings_dir = os.path.join(config_dir, "blender_mcp_bridge")
    os.makedirs(settings_dir, exist_ok=True)
    settings_path = os.path.join(settings_dir, "mcp-settings.json")

    loaded = dict(DEFAULT_SETTINGS)
    try:
        with open(settings_path, "r", encoding="utf-8") as file:
            saved = json.load(file)
        if isinstance(saved, dict):
            for key in DEFAULT_SETTINGS:
                if key in saved:
                    loaded[key] = bool(saved[key])
    except FileNotFoundError:
        pass
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        print(f"Blender MCP Bridge could not read settings: {exc}")

    SETTINGS.clear()
    SETTINGS.update(loaded)
    save_settings()
    return dict(SETTINGS)


def save_settings():
    """Atomically save the add-on's user preferences."""
    if not settings_path:
        return
    temporary_path = settings_path + ".tmp"
    try:
        with open(temporary_path, "w", encoding="utf-8") as file:
            json.dump(SETTINGS, file, indent=2, sort_keys=True)
            file.write("\n")
        os.replace(temporary_path, settings_path)
    except OSError as exc:
        STATE["error"] = f"Could not save settings: {exc}"
        print(f"Blender MCP Bridge: {STATE['error']}")
