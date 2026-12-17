"""Background and file-based Blender tools."""

from blender_mcp.background import execute_background_code, get_blendfile_summary
from mcp.types import ToolAnnotations


def register_background_tools(mcp):
    @mcp.tool(
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=True,
            open_world_hint=True,
        )
    )
    def execute_blender_code_for_cli(
        blend_file: str,
        code: str,
        blender_executable: str | None = None,
        timeout_seconds: int = 120,
    ) -> dict:
        """Run Python in a separate background Blender process against a .blend file.

        The file is opened read/write by Blender but is not saved automatically. Python is
        unsandboxed and can still read or write other files. Use only when explicitly asked.
        Set BLENDER_MCP_ALLOW_BACKGROUND_PYTHON=1 in the MCP server environment to enable
        arbitrary code. Pass blender_executable or set BLENDER_EXECUTABLE if Blender is not on PATH.
        """
        return execute_background_code(blend_file, code, blender_executable, timeout_seconds)

    @mcp.tool(
        annotations=ToolAnnotations(
            read_only_hint=True,
            destructive_hint=False,
            idempotent_hint=True,
        )
    )
    def get_blendfile_summary_datablocks(
        blend_file: str,
        blender_executable: str | None = None,
    ) -> dict:
        """Summarize scenes and major data-block counts in a .blend file without saving it."""
        return get_blendfile_summary(blend_file, blender_executable)
