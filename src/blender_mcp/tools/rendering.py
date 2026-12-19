"""Background render tools for saved Blender files."""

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
