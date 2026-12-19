"""Modifier inspection, configuration, apply, and removal tools."""

from blender_mcp.bridge import request
from blender_mcp.tools._annotations import CREATE, DESTRUCTIVE, DESTRUCTIVE_NONIDEMPOTENT, MUTATE, READ_ONLY


def register_modifier_tools(mcp):
    @mcp.tool(annotations=READ_ONLY)
    def list_modifiers(object_name: str) -> dict:
        """List modifiers on an object with viewport/render flags and common settings."""
        return request("list_modifiers", {"object_name": object_name})

    @mcp.tool(annotations=CREATE)
    def add_modifier(
        object_name: str,
        modifier_type: str,
        name: str | None = None,
        settings: dict | None = None,
    ) -> dict:
        """Add a Blender modifier such as SUBSURF, BEVEL, ARRAY, SOLIDIFY, or BOOLEAN."""
        return request("add_modifier", {
            "object_name": object_name,
            "modifier_type": modifier_type,
            "name": name,
            "settings": settings or {},
        })

    @mcp.tool(annotations=MUTATE)
    def set_modifier_settings(object_name: str, modifier_name: str, settings: dict) -> dict:
        """Set validated modifier properties by attribute name."""
        return request("set_modifier_settings", {
            "object_name": object_name,
            "modifier_name": modifier_name,
            "settings": settings,
        })

    @mcp.tool(annotations=DESTRUCTIVE_NONIDEMPOTENT)
    def apply_modifier(object_name: str, modifier_name: str) -> dict:
        """Apply a modifier to the object's data using a version-compatible operator context."""
        return request("apply_modifier", {"object_name": object_name, "modifier_name": modifier_name})

    @mcp.tool(annotations=DESTRUCTIVE)
    def remove_modifier(object_name: str, modifier_name: str) -> dict:
        """Remove a modifier from an object without applying it."""
        return request("remove_modifier", {"object_name": object_name, "modifier_name": modifier_name})