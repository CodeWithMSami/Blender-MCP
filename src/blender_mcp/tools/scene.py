"""Read-only scene inspection tools."""

from blender_mcp.bridge import request


def register_scene_tools(mcp):
    @mcp.tool()
    def get_scene_summary() -> dict:
        """Get the active Blender scene name, object count, and render dimensions."""
        return request("scene_summary")
