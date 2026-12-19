"""Opt-in arbitrary Python execution tool."""

from blender_mcp.bridge import request
from blender_mcp.tools._annotations import EXTERNAL


def register_execution_tools(mcp):
    @mcp.tool(annotations=EXTERNAL)
    def execute_blender_code(code: str, confirm_unsandboxed: bool = False) -> dict:
        """Execute Python inside Blender and return captured stdout, stderr, and optional `result`.

        Blender's add-on setting 'Allow Python execution' must be enabled and the caller must
        explicitly set confirm_unsandboxed=true. Code executes unsandboxed with Blender access
        and can change or delete scene data and files. Use only when the user explicitly asks
        to run code and after reviewing the exact code.
        """
        if confirm_unsandboxed is not True:
            raise PermissionError(
                "execute_blender_code is unsandboxed. Re-run with confirm_unsandboxed=true only "
                "after reviewing the code and accepting the risk."
            )
        return request("execute_python", {"code": code, "confirm_unsandboxed": True})