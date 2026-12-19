"""Allow-listed Blender operations, all dispatched on Blender's main thread."""

import contextlib
import io
import json
import math
import traceback

import bpy

from . import (
    ops_animation,
    ops_files,
    ops_geometry,
    ops_lighting,
    ops_materials,
    ops_modifiers,
    ops_objects,
    ops_rendering,
    ops_scene,
    ops_system,
)
from .settings import SETTINGS
from .validation import json_safe


MAX_PYTHON_CODE_BYTES = 100_000
MAX_CAPTURED_OUTPUT_CHARS = 100_000


class _BoundedTextBuffer:
    """Text stream that caps memory use while preserving print() behavior."""

    def __init__(self, max_chars):
        self.max_chars = max_chars
        self._buffer = io.StringIO()
        self.truncated = False

    def write(self, value):
        text = str(value)
        available = self.max_chars - self._buffer.tell()
        if available > 0:
            self._buffer.write(text[:available])
        if len(text) > max(available, 0):
            self.truncated = True
        return len(text)

    def flush(self):
        self._buffer.flush()

    def getvalue(self):
        return self._buffer.getvalue()


def _execute_python(params):
    if not SETTINGS.get("allow_python_execution"):
        raise PermissionError(
            "Python execution is disabled. Review the risks, then enable "
            "'Allow Python execution' in the Blender MCP add-on settings."
        )
    if params.get("confirm_unsandboxed") is not True:
        raise PermissionError(
            "Python execution is unsandboxed. Re-run with confirm_unsandboxed=true only after "
            "reviewing the code and accepting the risk."
        )

    code = params.get("code")
    if not isinstance(code, str) or not code.strip():
        raise ValueError("code must be a non-empty Python string.")
    if len(code.encode("utf-8")) > MAX_PYTHON_CODE_BYTES:
        raise ValueError("code exceeds the %d-byte limit." % MAX_PYTHON_CODE_BYTES)

    stdout = _BoundedTextBuffer(MAX_CAPTURED_OUTPUT_CHARS)
    stderr = _BoundedTextBuffer(MAX_CAPTURED_OUTPUT_CHARS)
    namespace = {"bpy": bpy, "math": math, "json": json, "__name__": "__blender_mcp__"}
    try:
        compiled = compile(code, "<blender-mcp>", "exec")
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exec(compiled, namespace, namespace)
    except BaseException as exc:
        traceback_text = traceback.format_exc(limit=12)
        output = stdout.getvalue()
        error_output = stderr.getvalue()
        details = "\n".join(part for part in (output, error_output, traceback_text) if part)
        raise RuntimeError(
            "Blender Python execution failed (%s: %s).\n%s" % (type(exc).__name__, exc, details)
        ) from exc

    return {
        "stdout": stdout.getvalue(),
        "stderr": stderr.getvalue(),
        "stdout_truncated": stdout.truncated,
        "stderr_truncated": stderr.truncated,
        "result": json_safe(namespace.get("result")),
    }


_HANDLERS = {
    "blender_info": ops_system.blender_info,
    "scene_summary": ops_scene.scene_summary,
    "list_scenes": ops_scene.list_scenes,
    "scene_details": ops_scene.scene_details,
    "scene_inventory": ops_scene.scene_inventory,
    "list_objects": ops_objects.list_objects,
    "create_cube": ops_objects.create_cube,
    "move_object": ops_objects.move_object,
    "object_details": ops_objects.get_object_details,
    "set_object_transform": ops_objects.set_object_transform,
    "rename_object": ops_objects.rename_object,
    "delete_object": ops_objects.delete_object,
    "duplicate_object": ops_objects.duplicate_object,
    "set_object_visibility": ops_objects.set_object_visibility,
    "set_object_parent": ops_objects.set_object_parent,
    "list_collections": ops_scene.list_collections,
    "create_collection": ops_scene.create_collection,
    "delete_collection": ops_scene.delete_collection,
    "move_object_to_collection": ops_scene.move_object_to_collection,
    "unlink_object_from_collection": ops_scene.unlink_object_from_collection,
    "select_objects": ops_scene.select_objects,
    "get_selected_objects": ops_scene.get_selected_objects,
    "create_primitive": ops_geometry.create_primitive,
    "mesh_info": ops_geometry.get_mesh_info,
    "set_mesh_vertex": ops_geometry.set_mesh_vertex,
    "add_mesh_geometry": ops_geometry.add_mesh_geometry,
    "add_mesh_edges": ops_geometry.add_mesh_edges,
    "delete_mesh_edges": ops_geometry.delete_mesh_edges,
    "delete_mesh_faces": ops_geometry.delete_mesh_faces,
    "delete_mesh_vertices": ops_geometry.delete_mesh_vertices,
    "mesh_operation": ops_geometry.mesh_operation,
    "set_object_mode": ops_geometry.set_object_mode,
    "list_materials": ops_materials.list_materials,
    "create_material": ops_materials.create_material,
    "update_material": ops_materials.update_material,
    "delete_material": ops_materials.delete_material,
    "assign_material": ops_materials.assign_material,
    "list_material_nodes": ops_materials.list_material_nodes,
    "add_material_node": ops_materials.add_material_node,
    "set_material_node_input": ops_materials.set_material_node_input,
    "connect_material_nodes": ops_materials.connect_material_nodes,
    "remove_material_node": ops_materials.remove_material_node,
    "list_modifiers": ops_modifiers.list_modifiers,
    "add_modifier": ops_modifiers.add_modifier,
    "set_modifier_settings": ops_modifiers.set_modifier_settings,
    "apply_modifier": ops_modifiers.apply_modifier,
    "remove_modifier": ops_modifiers.remove_modifier,
    "list_lights": ops_lighting.list_lights,
    "create_light": ops_lighting.create_light,
    "configure_light": ops_lighting.configure_light,
    "list_cameras": ops_lighting.list_cameras,
    "create_camera": ops_lighting.create_camera,
    "configure_camera": ops_lighting.configure_camera,
    "aim_camera": ops_lighting.aim_camera,
    "set_active_camera": ops_lighting.set_active_camera,
    "get_world_settings": ops_lighting.get_world_settings,
    "set_world_background": ops_lighting.set_world_background,
    "create_keyframe": ops_animation.create_keyframe,
    "list_animation": ops_animation.list_animation,
    "delete_keyframe": ops_animation.delete_keyframe,
    "set_animation_interpolation": ops_animation.set_animation_interpolation,
    "clear_animation": ops_animation.clear_animation,
    "get_scene_timeline": ops_animation.get_scene_timeline,
    "set_scene_timeline": ops_animation.set_scene_timeline,
    "get_render_settings": ops_rendering.get_render_settings,
    "set_render_settings": ops_rendering.set_render_settings,
    "capture_screenshot": ops_rendering.capture_screenshot,
    "get_file_info": ops_files.get_file_info,
    "save_blend_file": ops_files.save_blend_file,
    "open_blend_file": ops_files.open_blend_file,
    "export_scene": ops_files.export_scene,
    "import_scene": ops_files.import_scene,
    "execute_python": _execute_python,
}


def handle_request(method, params):
    """Dispatch an allow-listed method. This function always runs on Blender's main thread."""
    if not isinstance(method, str) or not method:
        raise ValueError("Bridge method must be a non-empty string.")
    if not isinstance(params, dict):
        raise ValueError("Bridge params must be a JSON object.")
    handler = _HANDLERS.get(method)
    if handler is None:
        raise ValueError("Unsupported bridge method: %r" % method)
    return handler(params)
