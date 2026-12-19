"""Shared setup helpers for tests that exercise the Blender add-on."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADDON_ROOT = ROOT / "addon"
if str(ADDON_ROOT) not in sys.path:
    sys.path.insert(0, str(ADDON_ROOT))

from fake_blender import install_fake_blender  # noqa: E402


state = install_fake_blender()


def reset_addon_environment(version=(3, 6, 0), user_config="/tmp/fake-blender-config"):
    """Reset fake Blender data and add-on runtime settings to safe defaults."""
    state.reset(version=version, user_config=user_config)
    from blender_mcp_bridge import settings as addon_settings

    addon_settings.SETTINGS.clear()
    addon_settings.SETTINGS.update(addon_settings.DEFAULT_SETTINGS)
    addon_settings.settings_path = ""
    addon_settings.STATE.update({
        "desired_running": False,
        "status": "Stopped",
        "error": "",
        "loading_settings": False,
        "next_retry": 0.0,
    })
    return state
