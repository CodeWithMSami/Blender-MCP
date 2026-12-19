"""Purpose-built background render jobs for existing Blender files."""

from __future__ import annotations

import json
from pathlib import Path

from blender_mcp.background import _blend_file_path, _resolve_blender_executable, _timeout
from blender_mcp.jobs import background_jobs

MIN_THUMBNAIL_DIMENSION = 64
MAX_THUMBNAIL_DIMENSION = 2048


def _output_file(value: str, overwrite: bool) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("output_path must be a non-empty path.")
    if not isinstance(overwrite, bool):
        raise ValueError("overwrite must be a boolean.")
    path = Path(value).expanduser().resolve()
    if path.suffix.lower() != ".png":
        raise ValueError("output_path must use the .png extension.")
    if not path.parent.is_dir():
        raise ValueError(f"Output directory does not exist: {path.parent}")
    if path.is_dir():
        raise ValueError(f"output_path points to a directory: {path}")
    if path.exists() and not overwrite:
        raise FileExistsError(f"Output already exists; set overwrite=true to replace it: {path}")
    return path


def _render_code(output_path: Path, overwrite: bool, max_dimension: int | None) -> str:
    options = json.dumps(
        {
            "output_path": str(output_path),
            "overwrite": overwrite,
            "max_dimension": max_dimension,
        },
        separators=(",", ":"),
    )
    return f'''import json
import os
import shutil
import uuid

options = json.loads({options!r})
output_path = options["output_path"]
overwrite = options["overwrite"]
scene = bpy.context.scene
if scene is None or scene.camera is None:
    raise RuntimeError("The .blend file has no active scene camera to render.")
if os.path.exists(output_path) and not overwrite:
    raise FileExistsError("Output already exists; refusing to overwrite it.")

render = scene.render
render.image_settings.file_format = "PNG"
render.use_file_extension = False
if options["max_dimension"] is not None:
    effective_width = max(1, round(render.resolution_x * render.resolution_percentage / 100))
    effective_height = max(1, round(render.resolution_y * render.resolution_percentage / 100))
    factor = min(1.0, options["max_dimension"] / max(effective_width, effective_height))
    render.resolution_x = max(1, round(effective_width * factor))
    render.resolution_y = max(1, round(effective_height * factor))
    render.resolution_percentage = 100
    if render.engine == "CYCLES":
        scene.cycles.samples = min(scene.cycles.samples, 16)

temporary_path = os.path.join(
    os.path.dirname(output_path),
    "." + os.path.basename(output_path[:-4]) + "." + uuid.uuid4().hex + ".tmp.png",
)
mcp_progress(0.05, "Rendering with Blender")
try:
    render.filepath = temporary_path
    bpy.ops.render.render(write_still=True)
    if not os.path.isfile(temporary_path):
        raise RuntimeError("Blender completed without creating the render output.")
    mcp_progress(0.9, "Saving rendered image")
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
    effective_width = max(1, round(render.resolution_x * render.resolution_percentage / 100))
    effective_height = max(1, round(render.resolution_y * render.resolution_percentage / 100))
    result = {{
        "output_path": output_path,
        "width": effective_width,
        "height": effective_height,
        "format": "PNG",
        "thumbnail": options["max_dimension"] is not None,
        "saved_automatically": False,
    }}
finally:
    if os.path.exists(temporary_path):
        os.unlink(temporary_path)
'''


def start_render_job(
    blend_file: str,
    output_path: str,
    blender_executable: str | None = None,
    timeout_seconds: int = 300,
    overwrite: bool = False,
    max_dimension: int | None = None,
) -> dict:
    """Render a .blend file to a PNG in background Blender and return a job ID."""
    blend_path = _blend_file_path(blend_file)
    executable = _resolve_blender_executable(blender_executable)
    timeout = _timeout(timeout_seconds)
    output = _output_file(output_path, overwrite)
    if max_dimension is not None:
        if isinstance(max_dimension, bool) or not isinstance(max_dimension, int):
            raise ValueError("max_dimension must be an integer.")
        if not MIN_THUMBNAIL_DIMENSION <= max_dimension <= MAX_THUMBNAIL_DIMENSION:
            raise ValueError(
                f"max_dimension must be between {MIN_THUMBNAIL_DIMENSION} and {MAX_THUMBNAIL_DIMENSION}."
            )
    code = _render_code(output, overwrite, max_dimension)
    started = background_jobs.start(
        str(blend_path),
        code,
        executable,
        timeout,
        _require_opt_in=False,
    )
    return {**started, "output_path": str(output), "thumbnail": max_dimension is not None}


def start_viewport_render(blend_file, output_path, blender_executable=None, timeout_seconds=300, overwrite=False):
    """Render the scene using its saved render settings."""
    return start_render_job(
        blend_file,
        output_path,
        blender_executable,
        timeout_seconds,
        overwrite,
    )


def start_thumbnail_render(
    blend_file,
    output_path,
    blender_executable=None,
    timeout_seconds=120,
    overwrite=False,
    max_dimension=512,
):
    """Render a proportionally scaled, lower-sample PNG thumbnail."""
    return start_render_job(
        blend_file,
        output_path,
        blender_executable,
        timeout_seconds,
        overwrite,
        max_dimension,
    )
