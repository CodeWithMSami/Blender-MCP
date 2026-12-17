"""Background and file-based Blender tools."""

from blender_mcp.background import execute_background_code, get_blendfile_summary
from blender_mcp.jobs import background_jobs
from mcp.types import ToolAnnotations


def register_background_tools(mcp):
    @mcp.tool(
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=True,
            open_world_hint=True,
        )
    )
    def start_blender_job(
        blend_file: str,
        code: str,
        blender_executable: str | None = None,
        timeout_seconds: int = 120,
    ) -> dict:
        """Start opt-in Python in background Blender and return a pollable job ID.

        Code may call mcp_progress(fraction, message) to report progress. Execution requires
        Allow background Python must be enabled in the shared MCP settings or Blender add-on Preferences.
        """
        return background_jobs.start(blend_file, code, blender_executable, timeout_seconds)

    @mcp.tool(
        annotations=ToolAnnotations(
            read_only_hint=True,
            destructive_hint=False,
            idempotent_hint=True,
        )
    )
    def get_blender_job_status(job_id: str) -> dict:
        """Get lifecycle state, optional script progress, and final result for a job."""
        return background_jobs.status(job_id)

    @mcp.tool(
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=True,
            idempotent_hint=True,
        )
    )
    def cancel_blender_job(job_id: str) -> dict:
        """Stop a running background Blender job."""
        return background_jobs.cancel(job_id)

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
        Enable Allow background Python in Blender MCP Preferences to permit arbitrary code.
        Pass blender_executable or set BLENDER_EXECUTABLE if Blender is not on PATH.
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
