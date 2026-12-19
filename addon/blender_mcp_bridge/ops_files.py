"""Project file save/open, export/import, and file inspection operations."""

import os

import bpy

from .compat import call_operator_with_fallback, operator_exists
from .ops_common import active_scene
from .validation import json_safe, optional_boolean, text


EXPORT_FORMATS = {"glb", "gltf", "fbx", "obj", "usd", "usda", "usdc"}
IMPORT_FORMATS = {"glb", "gltf", "fbx", "obj", "usd", "usda", "usdc"}
EXTENSIONS_BY_FORMAT = {
    "glb": (".glb",),
    "gltf": (".gltf", ".glb"),
    "fbx": (".fbx",),
    "obj": (".obj",),
    "usd": (".usd", ".usda", ".usdc"),
    "usda": (".usda", ".usd"),
    "usdc": (".usdc", ".usd"),
}


def _absolute_path(value, label, maximum=4096):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("%s must be a non-empty path." % label)
    value = text(value, label, 1, maximum, strip=False)
    return os.path.abspath(os.path.expanduser(value))


def _normalize_format(raw_format, path, label):
    if raw_format is None:
        extension = os.path.splitext(path)[1].lower().lstrip(".")
        raw_format = extension
    if not isinstance(raw_format, str) or not raw_format.strip():
        raise ValueError("%s must be a non-empty format name." % label)
    normalized = raw_format.strip().lower().lstrip(".")
    if normalized not in EXTENSIONS_BY_FORMAT:
        raise ValueError("%s must be one of: %s" % (label, ", ".join(sorted(EXPORT_FORMATS))))
    return normalized


def _check_output_file(path, extensions, overwrite):
    if not any(path.lower().endswith(extension) for extension in extensions):
        raise ValueError("File path must use one of these extensions: %s" % ", ".join(extensions))
    parent = os.path.dirname(path)
    if not os.path.isdir(parent):
        raise ValueError("Output directory does not exist: %s" % parent)
    if os.path.exists(path) and not overwrite:
        raise FileExistsError("Output already exists; set overwrite=true to replace it: %s" % path)


def get_file_info(params):
    path = getattr(bpy.data, "filepath", "")
    info = {
        "file_path": path,
        "is_saved": bool(getattr(bpy.data, "is_saved", False)),
        "is_dirty": bool(getattr(bpy.data, "is_dirty", False)),
        "blender_file_version": list(getattr(bpy.data, "version", [])),
        "scene_count": len(bpy.data.scenes),
    }
    if path and os.path.isfile(path):
        try:
            stat = os.stat(path)
            info["size_bytes"] = stat.st_size
            info["modified_timestamp"] = stat.st_mtime
        except OSError:
            pass
    return json_safe(info)


def save_blend_file(params):
    raw_path = params.get("filepath")
    overwrite = optional_boolean(params, "overwrite", default=False)
    copy = optional_boolean(params, "copy", default=False)
    current_path = getattr(bpy.data, "filepath", "")
    if raw_path is None:
        if copy:
            raise ValueError("copy=true requires an explicit filepath.")
        if not current_path:
            raise ValueError("Current project has not been saved yet; provide filepath.")
        try:
            result = bpy.ops.wm.save_mainfile()
        except (RuntimeError, TypeError) as exc:
            raise RuntimeError("Could not save Blender project: %s" % exc) from exc
        if "FINISHED" not in getattr(result, "__iter__", lambda: [])():
            raise RuntimeError("Blender did not save the project.")
        return {"filepath": current_path, "saved": True, "copy": copy}
    path = _absolute_path(raw_path, "filepath")
    if not path.lower().endswith(".blend"):
        raise ValueError("filepath must use the .blend extension.")
    parent = os.path.dirname(path)
    if not os.path.isdir(parent):
        raise ValueError("Output directory does not exist: %s" % parent)
    if os.path.exists(path) and os.path.abspath(path) != os.path.abspath(current_path) and not overwrite:
        raise FileExistsError("Project file already exists; set overwrite=true to replace it: %s" % path)
    try:
        result = bpy.ops.wm.save_as_mainfile(filepath=path, copy=copy)
    except (RuntimeError, TypeError) as exc:
        raise RuntimeError("Could not save Blender project: %s" % exc) from exc
    if "FINISHED" not in getattr(result, "__iter__", lambda: [])():
        raise RuntimeError("Blender did not save the project.")
    return {"filepath": path, "saved": True, "copy": copy, "current_filepath": getattr(bpy.data, "filepath", "")}


def open_blend_file(params):
    path = _absolute_path(params.get("filepath"), "filepath")
    if not path.lower().endswith(".blend"):
        raise ValueError("filepath must use the .blend extension.")
    if not os.path.isfile(path):
        raise ValueError("Blend file does not exist or is not a file: %s" % path)
    load_ui = optional_boolean(params, "load_ui", default=False)
    discard_unsaved = optional_boolean(params, "discard_unsaved", default=False)
    if getattr(bpy.data, "is_dirty", False) and not discard_unsaved:
        raise ValueError(
            "The current project has unsaved changes. Save it first or set discard_unsaved=true to open another file."
        )
    try:
        result = call_operator_with_fallback(
            bpy.ops,
            ("wm.open_mainfile",),
            [
                {"filepath": path, "load_ui": load_ui, "use_scripts": False},
                {"filepath": path, "load_ui": load_ui},
                {"filepath": path},
            ],
        )
    except (RuntimeError, TypeError, ValueError) as exc:
        raise RuntimeError("Could not open Blender project: %s" % exc) from exc
    if "FINISHED" not in getattr(result, "__iter__", lambda: [])():
        raise RuntimeError("Blender did not open the project.")
    scene = active_scene()
    return {
        "filepath": getattr(bpy.data, "filepath", path),
        "opened": True,
        "scene": scene.name,
        "object_count": len(scene.objects),
    }


def _export_operator(path, file_format, selected_only):
    extension = os.path.splitext(path)[1].lower()
    if file_format in {"glb", "gltf"}:
        export_format = "GLB" if extension == ".glb" or file_format == "glb" else "GLTF_SEPARATE"
        return call_operator_with_fallback(
            bpy.ops,
            ("export_scene.gltf",),
            [
                {"filepath": path, "export_format": export_format, "use_selection": selected_only},
                {"filepath": path, "export_format": export_format},
                {"filepath": path},
            ],
        )
    if file_format == "fbx":
        return call_operator_with_fallback(
            bpy.ops,
            ("export_scene.fbx",),
            [{"filepath": path, "use_selection": selected_only}, {"filepath": path}],
        )
    if file_format == "obj":
        if operator_exists(bpy.ops, "wm.obj_export"):
            return call_operator_with_fallback(
                bpy.ops,
                ("wm.obj_export",),
                [{"filepath": path, "export_selected_objects": selected_only}, {"filepath": path}],
            )
        return call_operator_with_fallback(
            bpy.ops,
            ("export_scene.obj",),
            [{"filepath": path, "use_selection": selected_only}, {"filepath": path}],
        )
    return call_operator_with_fallback(
        bpy.ops,
        ("wm.usd_export",),
        [{"filepath": path, "selected_objects_only": selected_only}, {"filepath": path}],
    )


def export_scene(params):
    path = _absolute_path(params.get("filepath"), "filepath")
    file_format = _normalize_format(params.get("format"), path, "format")
    if file_format not in EXPORT_FORMATS:
        raise ValueError("format must be one of: " + ", ".join(sorted(EXPORT_FORMATS)))
    selected_only = optional_boolean(params, "selected_only", default=False)
    overwrite = optional_boolean(params, "overwrite", default=False)
    _check_output_file(path, EXTENSIONS_BY_FORMAT[file_format], overwrite)
    try:
        result = _export_operator(path, file_format, selected_only)
    except (RuntimeError, TypeError, ValueError) as exc:
        raise RuntimeError("Could not export scene: %s" % exc) from exc
    if "FINISHED" not in getattr(result, "__iter__", lambda: [])():
        raise RuntimeError("Blender did not export the scene.")
    if not os.path.exists(path):
        raise RuntimeError("Blender reported success but did not create the export file.")
    return {
        "filepath": path,
        "format": file_format,
        "selected_only": selected_only,
        "size_bytes": os.path.getsize(path) if os.path.isfile(path) else None,
    }


def _import_operator(path, file_format):
    if file_format in {"glb", "gltf"}:
        return call_operator_with_fallback(bpy.ops, ("import_scene.gltf",), [{"filepath": path}])
    if file_format == "fbx":
        return call_operator_with_fallback(bpy.ops, ("import_scene.fbx",), [{"filepath": path}])
    if file_format == "obj":
        if operator_exists(bpy.ops, "wm.obj_import"):
            return call_operator_with_fallback(bpy.ops, ("wm.obj_import",), [{"filepath": path}])
        return call_operator_with_fallback(bpy.ops, ("import_scene.obj",), [{"filepath": path}])
    return call_operator_with_fallback(bpy.ops, ("wm.usd_import",), [{"filepath": path}])


def import_scene(params):
    path = _absolute_path(params.get("filepath"), "filepath")
    file_format = _normalize_format(params.get("format"), path, "format")
    if file_format not in IMPORT_FORMATS:
        raise ValueError("format must be one of: " + ", ".join(sorted(IMPORT_FORMATS)))
    if not os.path.isfile(path):
        raise ValueError("Import file does not exist or is not a file: %s" % path)
    if not any(path.lower().endswith(extension) for extension in EXTENSIONS_BY_FORMAT[file_format]):
        raise ValueError("File extension does not match format %r." % file_format)
    before = {obj.name for obj in bpy.data.objects}
    try:
        result = _import_operator(path, file_format)
    except (RuntimeError, TypeError, ValueError) as exc:
        raise RuntimeError("Could not import scene: %s" % exc) from exc
    if "FINISHED" not in getattr(result, "__iter__", lambda: [])():
        raise RuntimeError("Blender did not import the scene.")
    after = {obj.name for obj in bpy.data.objects}
    imported = sorted(after - before)
    return {
        "filepath": path,
        "format": file_format,
        "imported_object_count": len(imported),
        "imported_objects": imported[:200],
    }
