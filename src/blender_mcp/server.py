"""MCP server that controls Blender through the local add-on."""

from __future__ import annotations

from mcp.server import MCPServer

from blender_mcp import __version__
from blender_mcp.tools import register_tools


SERVER_INSTRUCTIONS = """\
Use these tools to inspect and edit the local Blender project through the Blender MCP Bridge add-on.

- Start with read-only inspection (get_blender_info, get_scene_details, list_scene_objects, get_object_details, get_scene_inventory) before changing the scene.
- Prefer the typed scene, collection, geometry, material, modifier, lighting, camera, animation, rendering, and file tools over arbitrary Python.
- All interactive operations require the Blender add-on to be enabled and reachable on the configured loopback address using the shared authentication token in mcp-settings.json.
- execute_blender_code and background Python execution are unsandboxed. Use them only when the user explicitly asks to run code, after reviewing the exact code and receiving explicit confirmation via confirm_unsandboxed=true. The corresponding add-on or shared settings opt-ins must also be enabled.
- Long rendering and background jobs return a job_id; poll get_blender_job_status and use cancel_blender_job to stop running work.
- Rendering, background file, and diagnostics tools operate on explicit .blend file paths and do not save files automatically. Check paths and existing outputs; overwrite or discard flags must be intentional.
- Blender runs on the user's machine. Do not claim a Blender version or operation succeeded unless the tool result confirms it. Report tool errors plainly and preserve user data.
"""

mcp = MCPServer("Blender MCP", version=__version__, instructions=SERVER_INSTRUCTIONS)
register_tools(mcp)


def main() -> None:
    """Run the MCP server over stdio for desktop MCP hosts."""
    mcp.run()


if __name__ == "__main__":
    main()
