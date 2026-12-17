"""MCP tools that control Blender through the local add-on."""

from __future__ import annotations

from mcp.server import MCPServer

from blender_mcp.bridge import request


mcp = MCPServer("Blender MCP")


@mcp.tool()
def get_scene_summary() -> dict:
    """Get the active Blender scene name, object count, and render dimensions."""
    return request("scene_summary")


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


def main() -> None:
    """Run the MCP server over stdio for desktop MCP hosts."""
    mcp.run()


if __name__ == "__main__":
    main()
