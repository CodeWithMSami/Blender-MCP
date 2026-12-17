"""Shared MCP settings used by the server and Blender add-on."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

DEFAULT_SETTINGS = {"allow_background_python": False}


def settings_path() -> Path:
    """Return the shared, version-independent user settings file path."""
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "blender_mcp_bridge" / "mcp-settings.json"


def load_settings() -> dict[str, bool]:
    """Load shared settings, falling back to safe defaults on invalid files."""
    loaded = dict(DEFAULT_SETTINGS)
    try:
        saved = json.loads(settings_path().read_text(encoding="utf-8"))
        if isinstance(saved, dict):
            value = saved.get("allow_background_python", False)
            if isinstance(value, bool):
                loaded["allow_background_python"] = value
    except (OSError, ValueError, TypeError):
        pass
    return loaded
