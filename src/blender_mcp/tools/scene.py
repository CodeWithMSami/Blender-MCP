"""Read-only scene and Blender inspection tools."""

from blender_mcp.bridge import request
from mcp.types import ToolAnnotations


def register_scene_tools(mcp):
    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True))
    def get_scene_summary() -> dict:
        """Get the active Blender scene name, object count, and render dimensions."""
        return request("scene_summary")

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True))
    def get_blender_info() -> dict:
        """Report the connected Blender version, Python runtime, platform, and compatibility capabilities."""
        return request("blender_info")

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True))
    def list_scenes() -> dict:
        """List scenes with object counts, active state, camera, frame range, and render engine."""
        return request("list_scenes")

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True))
    def get_scene_details(scene_name: str | None = None) -> dict:
        """Get detailed settings, collections, camera, world, units, and render state for a scene."""
        return request("scene_details", {"scene_name": scene_name})

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True))
    def get_scene_inventory() -> dict:
        """Return a bounded structured inventory of Blender data-blocks across the open project."""
        return request("scene_inventory")
