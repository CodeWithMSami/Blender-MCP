"""MCP tool registrations grouped by Blender capability."""

from .animation import register_animation_tools
from .background import register_background_tools
from .execution import register_execution_tools
from .files import register_file_tools
from .geometry import register_geometry_tools
from .lighting import register_lighting_tools
from .materials import register_material_tools
from .modifiers import register_modifier_tools
from .objects import register_object_tools
from .rendering import register_rendering_tools
from .scene import register_scene_tools


def register_tools(mcp):
    register_scene_tools(mcp)
    register_object_tools(mcp)
    register_geometry_tools(mcp)
    register_material_tools(mcp)
    register_modifier_tools(mcp)
    register_lighting_tools(mcp)
    register_animation_tools(mcp)
    register_execution_tools(mcp)
    register_background_tools(mcp)
    register_rendering_tools(mcp)
    register_file_tools(mcp)
