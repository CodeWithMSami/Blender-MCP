"""Allow-listed Blender scene operations, all called on Blender's main thread."""

import contextlib
import io
import json
import math
import traceback

import bpy

from .settings import SETTINGS


MAX_PYTHON_CODE_BYTES = 100_000
MAX_CAPTURED_OUTPUT_CHARS = 100_000
MAX_RESULT_ITEMS = 200
MAX_RESULT_DEPTH = 8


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


def _vector(value, label):
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError(f"{label} must contain exactly three numbers.")
    vector = [float(component) for component in value]
    if not all(math.isfinite(component) for component in vector):
        raise ValueError(f"{label} must contain finite numbers.")
    if any(abs(component) > 1_000_000 for component in vector):
        raise ValueError(f"{label} components must be within +/- 1,000,000.")
    return vector


def _json_safe(value, depth=0):
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else repr(value)
    if depth >= MAX_RESULT_DEPTH:
        return repr(value)[:1000]
    if isinstance(value, dict):
        items = list(value.items())[:MAX_RESULT_ITEMS]
        return {str(key)[:256]: _json_safe(item, depth + 1) for key, item in items}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(item, depth + 1) for item in list(value)[:MAX_RESULT_ITEMS]]
    return repr(value)[:1000]


def _execute_python(params):
    if not SETTINGS["allow_python_execution"]:
        raise PermissionError(
            "Python execution is disabled. Review the risks, then enable "
            "'Allow Python execution' in the Blender MCP add-on settings."
        )

    code = params.get("code")
    if not isinstance(code, str) or not code.strip():
        raise ValueError("code must be a non-empty Python string.")
    if len(code.encode("utf-8")) > MAX_PYTHON_CODE_BYTES:
        raise ValueError(f"code exceeds the {MAX_PYTHON_CODE_BYTES}-byte limit.")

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
        raise RuntimeError(f"Blender Python execution failed ({type(exc).__name__}: {exc}).\n{details}") from exc

    return {
        "stdout": stdout.getvalue(),
        "stderr": stderr.getvalue(),
        "stdout_truncated": stdout.truncated,
        "stderr_truncated": stderr.truncated,
        "result": _json_safe(namespace.get("result")),
    }


def _scene_summary(scene):
    return {
        "scene": scene.name,
        "object_count": len(scene.objects),
        "render_resolution": [scene.render.resolution_x, scene.render.resolution_y],
    }


def _list_objects(scene):
    return [
        {
            "name": obj.name,
            "type": obj.type,
            "location": [round(float(value), 6) for value in obj.location],
            "rotation_euler": [round(float(value), 6) for value in obj.rotation_euler],
            "scale": [round(float(value), 6) for value in obj.scale],
        }
        for obj in scene.objects
    ]


def _create_cube(scene, params):
    name = str(params.get("name", "MCP Cube")).strip()
    size = float(params.get("size", 2.0))
    location = _vector(params.get("location", [0, 0, 0]), "location")
    if not name or len(name) > 128:
        raise ValueError("name must contain 1 to 128 characters.")
    if not math.isfinite(size) or not 0.01 <= size <= 1000:
        raise ValueError("size must be between 0.01 and 1000 Blender units.")

    half = size / 2.0
    vertices = [
        (-half, -half, -half), (half, -half, -half), (half, half, -half), (-half, half, -half),
        (-half, -half, half), (half, -half, half), (half, half, half), (-half, half, half),
    ]
    faces = [
        (0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1),
        (1, 5, 6, 2), (2, 6, 7, 3), (4, 0, 3, 7),
    ]
    mesh = bpy.data.meshes.new(name + " Mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.location = location
    return {"name": obj.name, "type": obj.type, "location": location}


def _move_object(scene, params):
    name = str(params.get("name", ""))
    obj = scene.objects.get(name)
    if obj is None:
        raise ValueError(f"No object named {name!r} exists in the active scene.")
    location = _vector(params.get("location"), "location")
    obj.location = location
    return {"name": obj.name, "location": location}


def handle_request(method, params):
    """Dispatch an allow-listed method. This function always runs on Blender's main thread."""
    scene = bpy.context.scene
    handlers = {
        "scene_summary": lambda: _scene_summary(scene),
        "list_objects": lambda: _list_objects(scene),
        "create_cube": lambda: _create_cube(scene, params),
        "move_object": lambda: _move_object(scene, params),
        "execute_python": lambda: _execute_python(params),
    }
    handler = handlers.get(method)
    if handler is None:
        raise ValueError(f"Unsupported bridge method: {method!r}")
    return handler()
