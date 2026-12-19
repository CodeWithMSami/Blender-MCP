"""MCP tool registrations grouped by Blender capability."""

from .execution import register_execution_tools
from .background import register_background_tools
from .rendering import register_rendering_tools
from .objects import register_object_tools
from .scene import register_scene_tools


def register_tools(mcp):
    register_scene_tools(mcp)
    register_object_tools(mcp)
    register_execution_tools(mcp)
    register_background_tools(mcp)
    register_rendering_tools(mcp)
