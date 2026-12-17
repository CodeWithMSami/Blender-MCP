"""MCP tools that control Blender through the local add-on."""

from __future__ import annotations

from mcp.server import MCPServer

from blender_mcp.tools import register_tools


mcp = MCPServer("Blender MCP")
register_tools(mcp)


def main() -> None:
    """Run the MCP server over stdio for desktop MCP hosts."""
    mcp.run()


if __name__ == "__main__":
    main()
