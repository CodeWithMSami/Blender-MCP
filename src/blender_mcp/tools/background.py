"""Background and file-based Blender tools."""

from blender_mcp.background import (
    execute_background_code,
    get_blendfile_diagnostics as inspect_blendfile_diagnostics,
    get_blendfile_summary as inspect_blendfile_summary,
)
from blender_mcp.jobs import background_jobs
from blender_mcp.tools._annotations import EXTERNAL, EXTERNAL_READ_ONLY, READ_ONLY, DESTRUCTIVE


def require_background_confirmation(confirm_unsandboxed):
    if confirm_unsandboxed is not True:
        raise PermissionError(
            "Background Python execution is unsandboxed. Re-run with confirm_unsandboxed=true only "
            "after reviewing the code and accepting the risk."
        )


def register_background_tools(mcp):
    @mcp.tool(annotations=EXTERNAL)
    def start_blender_job(
        blend_file: str,
        code: str,
        blender_executable: str | None = None,
        timeout_seconds: int = 120,
        confirm_unsandboxed: bool = False,
    ) -> dict:
        """Start opt-in Python in background Blender and return a pollable job ID.

        Code may call mcp_progress(fraction, message) to report progress. Execution requires
        Allow background Python in shared MCP settings and confirm_unsandboxed=true after
        reviewing the exact code.
        """
        require_background_confirmation(confirm_unsandboxed)
        return background_jobs.start(blend_file, code, blender_executable, timeout_seconds)

    @mcp.tool(annotations=READ_ONLY)
    def get_blender_job_status(job_id: str) -> dict:
        """Get lifecycle state, optional script progress, and final result for a job."""
        return background_jobs.status(job_id)

    @mcp.tool(annotations=DESTRUCTIVE)
    def cancel_blender_job(job_id: str) -> dict:
        """Stop a running background Blender job."""
        return background_jobs.cancel(job_id)

    @mcp.tool(annotations=EXTERNAL)
    def execute_blender_code_for_cli(
        blend_file: str,
        code: str,
        blender_executable: str | None = None,
        timeout_seconds: int = 120,
        confirm_unsandboxed: bool = False,
    ) -> dict:
        """Run Python in a separate background Blender process against a .blend file.

        The file is opened by Blender but is not saved automatically. Python is unsandboxed
        and can read or write other files. Requires Allow background Python plus explicit
        confirm_unsandboxed=true after reviewing the exact code.
        """
        require_background_confirmation(confirm_unsandboxed)
        return execute_background_code(blend_file, code, blender_executable, timeout_seconds)

    @mcp.tool(annotations=EXTERNAL_READ_ONLY)
    def get_blendfile_summary_datablocks(
        blend_file: str,
        blender_executable: str | None = None,
    ) -> dict:
        """Summarize scenes and major data-block counts in a .blend file without saving it."""
        return inspect_blendfile_summary(blend_file, blender_executable)

    @mcp.tool(annotations=EXTERNAL_READ_ONLY)
    def get_blendfile_diagnostics(
        blend_file: str,
        blender_executable: str | None = None,
    ) -> dict:
        """Report missing external files, linked libraries, and project metadata for a .blend file."""
        return inspect_blendfile_diagnostics(blend_file, blender_executable)
