"""Keyframe, animation inspection, and timeline tools."""

from blender_mcp.bridge import request
from blender_mcp.tools._annotations import DESTRUCTIVE, MUTATE, READ_ONLY


def register_animation_tools(mcp):
    @mcp.tool(annotations=MUTATE)
    def create_keyframe(
        name: str,
        data_path: str,
        frame: int,
        value: float | int | bool | list[float],
        index: int = -1,
        interpolation: str | None = None,
    ) -> dict:
        """Insert a keyframe for object location, rotation, scale, visibility, or color.

        data_path supports location, rotation_euler, rotation_quaternion, rotation_axis_angle,
        scale, hide_viewport, hide_render, and color. Use index for one vector component.
        """
        return request("create_keyframe", {
            "name": name,
            "data_path": data_path,
            "frame": frame,
            "value": value,
            "index": index,
            "interpolation": interpolation,
        })

    @mcp.tool(annotations=READ_ONLY)
    def list_animation(name: str) -> dict:
        """Inspect an object's action, frame range, f-curves, and keyframes."""
        return request("list_animation", {"name": name})

    @mcp.tool(annotations=DESTRUCTIVE)
    def delete_keyframe(name: str, data_path: str, frame: int, index: int = -1) -> dict:
        """Delete keyframe points at a frame for an object data path and optional component index."""
        return request("delete_keyframe", {
            "name": name,
            "data_path": data_path,
            "frame": frame,
            "index": index,
        })

    @mcp.tool(annotations=MUTATE)
    def set_animation_interpolation(
        name: str,
        interpolation: str,
        data_path: str | None = None,
    ) -> dict:
        """Set keyframe interpolation, such as LINEAR, BEZIER, or CONSTANT, for an object."""
        return request("set_animation_interpolation", {
            "name": name,
            "interpolation": interpolation,
            "data_path": data_path,
        })

    @mcp.tool(annotations=DESTRUCTIVE)
    def clear_animation(name: str) -> dict:
        """Remove all animation data from an object."""
        return request("clear_animation", {"name": name})

    @mcp.tool(annotations=READ_ONLY)
    def get_scene_timeline() -> dict:
        """Read the active scene frame range, current frame, and FPS."""
        return request("get_scene_timeline")

    @mcp.tool(annotations=MUTATE)
    def set_scene_timeline(
        frame_start: int | None = None,
        frame_end: int | None = None,
        frame_current: int | None = None,
        fps: float | None = None,
    ) -> dict:
        """Update scene start/end frames, current frame, or frame rate."""
        return request("set_scene_timeline", {
            "frame_start": frame_start,
            "frame_end": frame_end,
            "frame_current": frame_current,
            "fps": fps,
        })