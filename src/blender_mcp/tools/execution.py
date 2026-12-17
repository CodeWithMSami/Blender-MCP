"""Opt-in arbitrary Python execution tool."""

from blender_mcp.bridge import request


def register_execution_tools(mcp):
    @mcp.tool()
    def execute_blender_code(code: str) -> dict:
        """Execute Python inside Blender and return captured stdout, stderr, and optional `result`.

        Blender's add-on setting 'Allow Python execution' must be enabled. Code executes
        unsandboxed with Blender access and can change or delete scene data and files.
        Use only when the user explicitly asks to run code.
        """
        return request("execute_python", {"code": code})
