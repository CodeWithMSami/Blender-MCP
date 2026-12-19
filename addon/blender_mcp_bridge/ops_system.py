"""Runtime information and capability inspection operations."""

import bpy

from .compat import runtime_info
from .validation import json_safe


ADDON_VERSION = "0.6.0"


def blender_info(params):
    info = runtime_info()
    info.update({
        "addon_version": ADDON_VERSION,
        "file_path": getattr(bpy.data, "filepath", ""),
        "is_dirty": bool(getattr(bpy.data, "is_dirty", False)),
        "is_saved": bool(getattr(bpy.data, "is_saved", False)),
    })
    return json_safe(info)

