"""Blender project save/open and import/export tools."""

from blender_mcp.bridge import request
from blender_mcp.tools._annotations import EXTERNAL, EXTERNAL_MUTATE, READ_ONLY


def register_file_tools(mcp):
    @mcp.tool(annotations=READ_ONLY)
    def get_file_info() -> dict:
        """Report the open project path, saved/dirty state, size, and Blender file version."""
        return request("get_file_info")

    @mcp.tool(annotations=EXTERNAL)
    def save_blend_file(
        filepath: str | None = None,
        overwrite: bool = False,
        copy: bool = False,
    ) -> dict:
        """Save the current project, or save-as to an explicit .blend path with overwrite protection."""
        return request("save_blend_file", {"filepath": filepath, "overwrite": overwrite, "copy": copy})

    @mcp.tool(annotations=EXTERNAL)
    def open_blend_file(filepath: str, load_ui: bool = False, discard_unsaved: bool = False) -> dict:
        """Open an existing .blend project; scripts are disabled for safety.

        If the current project has unsaved changes, set discard_unsaved=true only after
        confirming those changes are no longer needed.
        """
        return request("open_blend_file", {
            "filepath": filepath,
            "load_ui": load_ui,
            "discard_unsaved": discard_unsaved,
        })

    @mcp.tool(annotations=EXTERNAL)
    def export_scene(
        filepath: str,
        format: str | None = None,
        selected_only: bool = False,
        overwrite: bool = False,
    ) -> dict:
        """Export the active scene to GLB/glTF, FBX, OBJ, or USD using version-compatible operators."""
        return request("export_scene", {
            "filepath": filepath,
            "format": format,
            "selected_only": selected_only,
            "overwrite": overwrite,
        })

    @mcp.tool(annotations=EXTERNAL_MUTATE)
    def import_scene(filepath: str, format: str | None = None) -> dict:
        """Import GLB/glTF, FBX, OBJ, or USD content into the current project."""
        return request("import_scene", {"filepath": filepath, "format": format})