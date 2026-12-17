"""Scene object listing and editing tools."""

from blender_mcp.bridge import request


def register_object_tools(mcp):
    @mcp.tool()
    def list_scene_objects() -> list[dict]:
        """List objects in the active Blender scene with their type and transform."""
        return request("list_objects")

    @mcp.tool()
    def create_cube(name: str = "MCP Cube", size: float = 2.0, location: list[float] | None = None) -> dict:
        """Create a cube mesh in the active scene. Size must be between 0.01 and 1000 Blender units."""
        return request("create_cube", {"name": name, "size": size, "location": location or [0, 0, 0]})

    @mcp.tool()
    def move_object(name: str, location: list[float]) -> dict:
        """Move a named scene object to an XYZ location, in Blender units."""
        return request("move_object", {"name": name, "location": location})
