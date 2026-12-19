"""Background render, render settings, and screenshot tools."""

from blender_mcp.bridge import request
from blender_mcp.tools._annotations import EXTERNAL, MUTATE

from blender_mcp.rendering import start_thumbnail_render, start_viewport_render
from mcp.types import ToolAnnotations

def register_rendering_tools(mcp):
    @mcp.tool(
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=True,
            open_world_hint=True,
        )
    )
    def render_viewport_to_path(
        blend_file: str,
        output_path: str,
        blender_executable: str | None = None,
        timeout_seconds: int = 300,
        overwrite: bool = False,
    ) -> dict:
        """Start a full scene render from a saved .blend file and return a pollable job ID.

        The render uses the file's active scene camera and render settings, writes PNG only,
        and never saves changes to the .blend file. Existing output files are protected unless
        overwrite=true is supplied. Poll get_blender_job_status for the final image details.
        """
        return start_viewport_render(
            blend_file,
            output_path,
            blender_executable,
            timeout_seconds,
            overwrite,
        )

    @mcp.tool(
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=True,
            open_world_hint=True,
        )
    )
    def render_thumbnail_to_path(
        blend_file: str,
        output_path: str,
        blender_executable: str | None = None,
        timeout_seconds: int = 120,
        overwrite: bool = False,
        max_dimension: int = 512,
    ) -> dict:
        """Start a low-resolution PNG thumbnail render and return a pollable job ID.

        The thumbnail preserves the scene aspect ratio, limits its largest dimension, and caps
        Cycles samples at 16. Poll get_blender_job_status for completion and image details.
        """
        return start_thumbnail_render(
            blend_file,
            output_path,
            blender_executable,
            timeout_seconds,
            overwrite,
            max_dimension,
        )

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True))
    def get_render_settings(scene_name: str | None = None) -> dict:
        """Inspect the active scene render engine, resolution, format, and engine samples."""
        return request("get_render_settings", {"scene_name": scene_name})

    @mcp.tool(annotations=MUTATE)
    def set_render_settings(
        scene_name: str | None = None,
        engine: str | None = None,
        resolution_x: int | None = None,
        resolution_y: int | None = None,
        resolution_percentage: int | None = None,
        film_transparent: bool | None = None,
        file_format: str | None = None,
        color_mode: str | None = None,
        samples: int | None = None,
        filepath: str | None = None,
    ) -> dict:
        """Update validated interactive scene render settings with engine-name compatibility mapping."""
        return request("set_render_settings", {
            "scene_name": scene_name,
            "engine": engine,
            "resolution_x": resolution_x,
            "resolution_y": resolution_y,
            "resolution_percentage": resolution_percentage,
            "film_transparent": film_transparent,
            "file_format": file_format,
            "color_mode": color_mode,
            "samples": samples,
            "filepath": filepath,
        })

    @mcp.tool(annotations=EXTERNAL)
    def capture_screenshot(output_path: str, overwrite: bool = False) -> dict:
        """Capture the interactive Blender window to a PNG with overwrite protection."""
        return request("capture_screenshot", {"output_path": output_path, "overwrite": overwrite})