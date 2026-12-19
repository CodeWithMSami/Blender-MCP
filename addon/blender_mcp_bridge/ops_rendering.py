"""Interactive render settings and viewport screenshot operations."""

import os
import shutil
import struct
import uuid

import bpy

from .compat import resolve_engine_name
from .ops_common import get_scene
from .validation import (
    boolean,
    json_safe,
    optional_boolean,
    optional_int,
    optional_text,
)


ALLOWED_FILE_FORMATS = {"PNG", "JPEG", "BMP", "TIFF", "OPEN_EXR", "OPEN_EXR_MULTILAYER", "TARGA", "WEBP"}
ALLOWED_COLOR_MODES = {"BW", "RGB", "RGBA"}
ALLOWED_ENGINES = {"CYCLES", "BLENDER_EEVEE", "BLENDER_EEVEE_NEXT", "BLENDER_WORKBENCH", "EEVEE"}


def _eevee_samples_setting(scene):
    eevee = getattr(scene, "eevee", None)
    if eevee is None:
        return None, None
    for attribute in ("taa_render_samples", "taa_samples"):
        if hasattr(eevee, attribute):
            return eevee, attribute
    return None, None


def _render_summary(scene):
    render = scene.render
    info = {
        "scene": scene.name,
        "engine": render.engine,
        "resolution_x": render.resolution_x,
        "resolution_y": render.resolution_y,
        "resolution_percentage": render.resolution_percentage,
        "file_format": render.image_settings.file_format,
        "color_mode": render.image_settings.color_mode,
        "film_transparent": bool(getattr(render, "film_transparent", False)),
        "filepath": render.filepath,
        "fps": getattr(render, "fps", None),
        "fps_base": getattr(render, "fps_base", None),
        "use_file_extension": bool(getattr(render, "use_file_extension", True)),
    }
    if hasattr(scene, "cycles"):
        info["cycles_samples"] = getattr(scene.cycles, "samples", None)
        info["cycles_device"] = getattr(scene.cycles, "device", None)
    eevee, eevee_attribute = _eevee_samples_setting(scene)
    if eevee is not None:
        info["eevee_taa_render_samples"] = getattr(eevee, eevee_attribute, None)
    view_settings = getattr(scene, "view_settings", None)
    if view_settings is not None:
        info["view_transform"] = getattr(view_settings, "view_transform", None)
        info["look"] = getattr(view_settings, "look", None)
    return json_safe(info)


def get_render_settings(params):
    scene = get_scene(params.get("scene_name"))
    return _render_summary(scene)


def set_render_settings(params):
    scene = get_scene(params.get("scene_name"))
    render = scene.render
    engine = optional_text(params, "engine", default=None, maximum=64)
    resolved_engine = None
    if engine is not None:
        normalized = engine.upper()
        if normalized not in ALLOWED_ENGINES:
            raise ValueError("engine must be one of: " + ", ".join(sorted(ALLOWED_ENGINES)))
        resolved_engine = resolve_engine_name(normalized)
    resolution_x = optional_int(params, "resolution_x", default=None, minimum=1, maximum=16384)
    resolution_y = optional_int(params, "resolution_y", default=None, minimum=1, maximum=16384)
    percentage = optional_int(params, "resolution_percentage", default=None, minimum=1, maximum=400)
    film_transparent = optional_boolean(params, "film_transparent", default=None)
    file_format = optional_text(params, "file_format", default=None, maximum=32)
    if file_format is not None:
        file_format = file_format.upper()
        if file_format not in ALLOWED_FILE_FORMATS:
            raise ValueError("file_format must be one of: " + ", ".join(sorted(ALLOWED_FILE_FORMATS)))
    color_mode = optional_text(params, "color_mode", default=None, maximum=16)
    if color_mode is not None:
        color_mode = color_mode.upper()
        if color_mode not in ALLOWED_COLOR_MODES:
            raise ValueError("color_mode must be one of: " + ", ".join(sorted(ALLOWED_COLOR_MODES)))
    samples = optional_int(params, "samples", default=None, minimum=1, maximum=65536)
    samples_target = None
    if samples is not None:
        target_engine = resolved_engine if resolved_engine is not None else getattr(render, "engine", "")
        if target_engine == "CYCLES":
            if not hasattr(scene, "cycles"):
                raise ValueError("Cycles render settings are not available in this Blender session.")
            samples_target = ("cycles", None)
        elif target_engine in {"BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"}:
            eevee, eevee_attribute = _eevee_samples_setting(scene)
            if eevee is None:
                raise ValueError("The active render engine does not support the samples setting here.")
            samples_target = ("eevee", (eevee, eevee_attribute))
        else:
            raise ValueError("The active render engine does not support the samples setting here.")
    filepath = optional_text(params, "filepath", default=None, maximum=4096)
    changed = [
        key for key, value in (
            ("engine", resolved_engine),
            ("resolution_x", resolution_x),
            ("resolution_y", resolution_y),
            ("resolution_percentage", percentage),
            ("film_transparent", film_transparent),
            ("file_format", file_format),
            ("color_mode", color_mode),
            ("samples", samples),
            ("filepath", filepath),
        ) if value is not None
    ]
    if not changed:
        raise ValueError("Provide at least one render setting to change.")
    if resolved_engine is not None:
        try:
            render.engine = resolved_engine
        except (TypeError, ValueError) as exc:
            raise ValueError("Render engine %r is not available in this Blender version: %s" % (engine, exc)) from exc
    if resolution_x is not None:
        render.resolution_x = resolution_x
    if resolution_y is not None:
        render.resolution_y = resolution_y
    if percentage is not None:
        render.resolution_percentage = percentage
    if film_transparent is not None:
        render.film_transparent = film_transparent
    if file_format is not None:
        render.image_settings.file_format = file_format
    if color_mode is not None:
        render.image_settings.color_mode = color_mode
    if samples is not None:
        if samples_target[0] == "cycles":
            scene.cycles.samples = samples
        else:
            eevee, eevee_attribute = samples_target[1]
            setattr(eevee, eevee_attribute, samples)
    if filepath is not None:
        render.filepath = filepath
    result = _render_summary(scene)
    result["changed"] = changed
    return result


def _prepare_png_output(value, overwrite):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("output_path must be a non-empty path.")
    path = os.path.abspath(os.path.expanduser(value))
    if not path.lower().endswith(".png"):
        raise ValueError("output_path must use the .png extension.")
    parent = os.path.dirname(path)
    if not os.path.isdir(parent):
        raise ValueError("Output directory does not exist: %s" % parent)
    if os.path.isdir(path):
        raise ValueError("output_path points to a directory: %s" % path)
    if os.path.exists(path) and not overwrite:
        raise FileExistsError("Output already exists; set overwrite=true to replace it: %s" % path)
    return path


def _png_dimensions(path):
    try:
        with open(path, "rb") as image_file:
            header = image_file.read(24)
        if len(header) >= 24 and header[:8] == b"\x89PNG\r\n\x1a\n":
            width, height = struct.unpack(">II", header[16:24])
            return int(width), int(height)
    except OSError:
        pass
    return None, None


def capture_screenshot(params):
    output_path = _prepare_png_output(params.get("output_path"), boolean(params.get("overwrite", False), "overwrite"))
    if getattr(bpy.app, "background", False) or getattr(bpy.context, "window", None) is None:
        raise RuntimeError("Viewport screenshots require an interactive Blender window.")
    temporary_path = os.path.join(
        os.path.dirname(output_path),
        "." + os.path.basename(output_path[:-4]) + "." + uuid.uuid4().hex + ".tmp.png",
    )
    try:
        try:
            result = bpy.ops.screen.screenshot(filepath=temporary_path)
        except (RuntimeError, TypeError) as exc:
            raise RuntimeError("Blender could not capture a screenshot: %s" % exc) from exc
        if "FINISHED" not in getattr(result, "__iter__", lambda: [])():
            raise RuntimeError("Blender did not finish capturing the screenshot.")
        if not os.path.isfile(temporary_path):
            raise RuntimeError("Blender completed without creating the screenshot file.")
        overwrite = bool(params.get("overwrite", False))
        if overwrite:
            os.replace(temporary_path, output_path)
        else:
            try:
                os.link(temporary_path, output_path)
            except FileExistsError:
                raise
            except OSError:
                with open(temporary_path, "rb") as source_file:
                    with open(output_path, "xb") as destination_file:
                        shutil.copyfileobj(source_file, destination_file)
            os.unlink(temporary_path)
        width, height = _png_dimensions(output_path)
        return {
            "output_path": output_path,
            "width": width,
            "height": height,
            "format": "PNG",
        }
    finally:
        if os.path.exists(temporary_path):
            try:
                os.unlink(temporary_path)
            except OSError:
                pass
