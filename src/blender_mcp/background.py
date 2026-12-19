"""Run read-only or user-supplied Python against a .blend file in background Blender."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Any

from blender_mcp.settings import load_settings


MAX_CODE_BYTES = 100_000
MAX_OUTPUT_CHARS = 100_000
MIN_TIMEOUT_SECONDS = 1
MAX_TIMEOUT_SECONDS = 3600


class BackgroundBlenderError(RuntimeError):
    """Raised when a background Blender job cannot be started or completed."""


_RUNNER_TEMPLATE = r'''import bpy
import json
import math
import sys
import traceback

arguments = sys.argv[sys.argv.index("--") + 1:]
source_path, result_path, progress_path = arguments[0], arguments[1], arguments[2]
with open(source_path, "r", encoding="utf-8") as source_file:
    source = source_file.read()
namespace = {"bpy": bpy, "math": math, "json": json, "__name__": "__blender_mcp_cli__"}

def mcp_progress(fraction, message=""):
    """Report optional progress to the Blender MCP job poller."""
    try:
        fraction = float(fraction)
    except (TypeError, ValueError):
        raise ValueError("progress fraction must be numeric")
    if not math.isfinite(fraction):
        raise ValueError("progress fraction must be finite")
    fraction = max(0.0, min(1.0, fraction))
    payload = {"progress": fraction, "message": str(message)[:1000]}
    temporary_path = progress_path + ".tmp"
    with open(temporary_path, "w", encoding="utf-8") as progress_file:
        json.dump(payload, progress_file, separators=(",", ":"))
    import os
    os.replace(temporary_path, progress_path)

namespace["mcp_progress"] = mcp_progress

def json_safe(value, depth=0):
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else repr(value)
    if depth >= 8:
        return repr(value)[:1000]
    if isinstance(value, dict):
        return {str(key)[:256]: json_safe(item, depth + 1) for key, item in list(value.items())[:200]}
    if isinstance(value, (list, tuple, set)):
        return [json_safe(item, depth + 1) for item in list(value)[:200]]
    return repr(value)[:1000]

try:
    exec(compile(source, "<blender-mcp-background>", "exec"), namespace, namespace)
except BaseException:
    traceback.print_exc(file=sys.stderr)
    raise
payload = {"blender_version": bpy.app.version_string, "result": json_safe(namespace.get("result"))}
with open(result_path, "w", encoding="utf-8") as result_file:
    json.dump(payload, result_file, separators=(",", ":"))
'''


def _blend_file_path(value: str) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("blend_file must be a non-empty path.")
    path = Path(value).expanduser().resolve()
    if path.suffix.lower() != ".blend":
        raise ValueError("blend_file must point to a .blend file.")
    if not path.is_file():
        raise ValueError(f"Blend file does not exist or is not a file: {path}")
    return path


def _resolve_blender_executable(value: str | None) -> str:
    configured = value or os.environ.get("BLENDER_EXECUTABLE")
    if configured:
        path = Path(configured).expanduser()
        if path.is_file():
            return str(path.resolve())
        resolved = shutil.which(configured)
        if resolved:
            return resolved
        raise ValueError(f"Blender executable was not found: {configured}")

    resolved = shutil.which("blender")
    if resolved:
        return resolved
    raise ValueError(
        "Blender executable was not found. Pass blender_executable or set "
        "the BLENDER_EXECUTABLE environment variable."
    )


def _timeout(value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("timeout_seconds must be an integer.")
    if not MIN_TIMEOUT_SECONDS <= value <= MAX_TIMEOUT_SECONDS:
        raise ValueError(
            f"timeout_seconds must be between {MIN_TIMEOUT_SECONDS} and {MAX_TIMEOUT_SECONDS}."
        )
    return value


class _BoundedCapture:
    def __init__(self, limit: int):
        self.limit = limit
        self.parts: list[str] = []
        self.length = 0
        self.truncated = False

    def drain(self, stream) -> None:
        while True:
            chunk = stream.read(8192)
            if not chunk:
                break
            text = chunk.decode("utf-8", errors="replace")
            remaining = self.limit - self.length
            if remaining > 0:
                part = text[:remaining]
                self.parts.append(part)
                self.length += len(part)
            if len(text) > max(remaining, 0):
                self.truncated = True

    def text(self) -> str:
        return "".join(self.parts)


def execute_background_code(
    blend_file: str,
    code: str,
    blender_executable: str | None = None,
    timeout_seconds: int = 120,
    _require_opt_in: bool = True,
    _process_started=None,
    _progress_path: str | None = None,
) -> dict[str, Any]:
    """Execute code in a background Blender process without saving the file automatically."""
    enabled = load_settings()["allow_background_python"]
    if _require_opt_in and not enabled:
        raise PermissionError(
            "Background Python execution is disabled. Enable 'Allow background Python' "
            "in Blender MCP add-on Preferences or in the shared mcp-settings.json settings file."
        )
    if not isinstance(code, str) or not code.strip():
        raise ValueError("code must be a non-empty Python string.")
    if len(code.encode("utf-8")) > MAX_CODE_BYTES:
        raise ValueError(f"code exceeds the {MAX_CODE_BYTES}-byte limit.")

    blend_path = _blend_file_path(blend_file)
    executable = _resolve_blender_executable(blender_executable)
    timeout = _timeout(timeout_seconds)
    result_payload = None
    with tempfile.TemporaryDirectory(prefix="blender-mcp-") as temporary_directory:
        temporary_path = Path(temporary_directory)
        code_path = temporary_path / "user_code.py"
        runner_path = temporary_path / "runner.py"
        result_path = temporary_path / "result.json"
        progress_path = Path(_progress_path) if _progress_path else temporary_path / "progress.json"
        code_path.write_text(code, encoding="utf-8")
        runner_path.write_text(_RUNNER_TEMPLATE, encoding="utf-8")
        command = [
            executable,
            "--background",
            "--factory-startup",
            "--disable-autoexec",
            str(blend_path),
            "--python-exit-code",
            "1",
            "--python",
            str(runner_path),
            "--",
            str(code_path),
            str(result_path),
            str(progress_path),
        ]

        try:
            process = subprocess.Popen(
                command,
                cwd=str(blend_path.parent),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
        except OSError as exc:
            raise BackgroundBlenderError(f"Could not start Blender: {exc}") from exc

        stdout_capture = _BoundedCapture(MAX_OUTPUT_CHARS)
        stderr_capture = _BoundedCapture(MAX_OUTPUT_CHARS)
        stdout_thread = threading.Thread(target=stdout_capture.drain, args=(process.stdout,), daemon=True)
        stderr_thread = threading.Thread(target=stderr_capture.drain, args=(process.stderr,), daemon=True)
        stdout_thread.start()
        stderr_thread.start()
        if _process_started:
            _process_started(process)
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            process.kill()
            process.wait()
            stdout_thread.join()
            stderr_thread.join()
            stderr = stderr_capture.text()
            details = f"\nBlender stderr (truncated):\n{stderr[-4000:]}" if stderr else ""
            raise BackgroundBlenderError(
                f"Background Blender execution exceeded {timeout} seconds.{details}"
            ) from exc
        finally:
            if process.poll() is not None:
                stdout_thread.join()
                stderr_thread.join()
            if process.stdout:
                process.stdout.close()
            if process.stderr:
                process.stderr.close()

        try:
            result_payload = json.loads(result_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            result_payload = None
        except (OSError, json.JSONDecodeError) as exc:
            raise BackgroundBlenderError("Blender returned malformed structured output.") from exc

    stdout = stdout_capture.text()
    stderr = stderr_capture.text()

    if process.returncode != 0:
        details = f"\nBlender stderr:\n{stderr[-4000:]}" if stderr else ""
        raise BackgroundBlenderError(
            f"Background Blender exited with status {process.returncode}.{details}"
        )
    if result_payload is None:
        raise BackgroundBlenderError("Background Blender finished without returning structured output.")

    return {
        "blend_file": str(blend_path),
        "blender_version": result_payload.get("blender_version"),
        "stdout": stdout,
        "stderr": stderr,
        "stdout_truncated": stdout_capture.truncated,
        "stderr_truncated": stderr_capture.truncated,
        "result": result_payload.get("result"),
        "saved_automatically": False,
    }


def get_blendfile_diagnostics(blend_file: str, blender_executable: str | None = None) -> dict[str, Any]:
    """Inspect external references, linked libraries, and file metadata without saving."""
    code = '''
import bpy
import os

MAX_ENTRIES = 500
missing = []
seen_missing = set()
external = []
libraries = []
truncated = False

def resolve_path(value):
    try:
        return os.path.abspath(bpy.path.abspath(value))
    except Exception:
        return os.path.abspath(value)

def check_reference(kind, name, raw_path, mapped=True):
    global truncated
    if not isinstance(raw_path, str) or not raw_path.strip():
        return
    resolved = resolve_path(raw_path)
    exists = os.path.exists(resolved)
    entry = {
        "kind": kind,
        "name": name,
        "path": raw_path,
        "resolved_path": resolved,
        "exists": exists,
    }
    if len(external) < MAX_ENTRIES:
        external.append(entry)
    else:
        truncated = True
    if not exists and resolved not in seen_missing:
        if len(missing) < MAX_ENTRIES:
            missing.append(entry)
            seen_missing.add(resolved)
        else:
            truncated = True

for library in list(bpy.data.libraries)[:MAX_ENTRIES]:
    raw_path = getattr(library, "filepath", "")
    resolved = resolve_path(raw_path) if raw_path else ""
    entry = {
        "name": library.name,
        "path": raw_path,
        "resolved_path": resolved,
        "exists": bool(resolved) and os.path.isfile(resolved),
    }
    if len(libraries) < MAX_ENTRIES:
        libraries.append(entry)
    else:
        truncated = True
    if raw_path and not entry["exists"]:
        check_reference("library", library.name, raw_path)

for image in list(bpy.data.images)[:MAX_ENTRIES]:
    if getattr(image, "packed_file", None) is not None:
        continue
    if getattr(image, "source", "") in {"FILE", "SEQUENCE", "MOVIE"}:
        check_reference("image", image.name, getattr(image, "filepath", ""))

for sound in list(bpy.data.sounds)[:MAX_ENTRIES]:
    if getattr(sound, "packed_file", None) is not None:
        continue
    check_reference("sound", sound.name, getattr(sound, "filepath", ""))

for clip in list(bpy.data.movieclips)[:MAX_ENTRIES]:
    check_reference("movieclip", clip.name, getattr(clip, "filepath", ""))

for cache in list(bpy.data.cache_files)[:MAX_ENTRIES]:
    check_reference("cache_file", cache.name, getattr(cache, "filepath", ""))

for font in list(bpy.data.fonts)[:MAX_ENTRIES]:
    if getattr(font, "packed_file", None) is not None:
        continue
    check_reference("font", font.name, getattr(font, "filepath", ""))

for volume in list(getattr(bpy.data, "volumes", []))[:MAX_ENTRIES]:
    check_reference("volume", volume.name, getattr(volume, "filepath", ""))

if hasattr(bpy.utils, "blend_paths"):
    try:
        for raw_path in list(bpy.utils.blend_paths(absolute=False, packed=False, local=True))[:MAX_ENTRIES]:
            check_reference("blend_path", "", raw_path)
    except Exception:
        pass

file_path = bpy.data.filepath
file_info = {
    "filepath": file_path,
    "blender_file_version": list(getattr(bpy.data, "version", [])),
    "is_saved": bool(getattr(bpy.data, "is_saved", False)),
    "is_dirty": bool(getattr(bpy.data, "is_dirty", False)),
}
if file_path and os.path.isfile(file_path):
    try:
        stat = os.stat(file_path)
        file_info["size_bytes"] = stat.st_size
        file_info["modified_timestamp"] = stat.st_mtime
    except OSError:
        pass
    backup_path = file_path + "1"
    if os.path.isfile(backup_path):
        try:
            backup_stat = os.stat(backup_path)
            file_info["backup"] = {
                "path": backup_path,
                "size_bytes": backup_stat.st_size,
                "modified_timestamp": backup_stat.st_mtime,
            }
        except OSError:
            pass

result = {
    "file": file_info,
    "libraries": libraries,
    "external_references": external,
    "missing_files": missing,
    "truncated": truncated,
    "counts": {
        "libraries": len(bpy.data.libraries),
        "external_references": len(external),
        "missing_files": len(missing),
    },
}
'''
    execution = execute_background_code(
        blend_file=blend_file,
        code=code,
        blender_executable=blender_executable,
        timeout_seconds=120,
        _require_opt_in=False,
    )
    return {
        "blend_file": execution["blend_file"],
        "blender_version": execution["blender_version"],
        "diagnostics": execution["result"],
    }


def get_blendfile_summary(blend_file: str, blender_executable: str | None = None) -> dict[str, Any]:
    """Open a .blend file in background Blender and return a bounded data-block summary."""
    code = '''
import bpy
scene_counts = {}
for obj in bpy.data.objects:
    scene_counts[obj.type] = scene_counts.get(obj.type, 0) + 1
result = {
    "filepath": bpy.data.filepath,
    "scene_count": len(bpy.data.scenes),
    "scenes": [scene.name for scene in list(bpy.data.scenes)[:100]],
    "object_count": len(bpy.data.objects),
    "objects_by_type": scene_counts,
    "datablocks": {
        "collections": len(bpy.data.collections),
        "meshes": len(bpy.data.meshes),
        "materials": len(bpy.data.materials),
        "cameras": len(bpy.data.cameras),
        "lights": len(bpy.data.lights),
    },
    "active_scene": bpy.context.scene.name if bpy.context.scene else None,
    "render_resolution": [bpy.context.scene.render.resolution_x, bpy.context.scene.render.resolution_y] if bpy.context.scene else None,
}
'''
    execution = execute_background_code(
        blend_file=blend_file,
        code=code,
        blender_executable=blender_executable,
        timeout_seconds=120,
        _require_opt_in=False,
    )
    return {
        "blend_file": execution["blend_file"],
        "blender_version": execution["blender_version"],
        "summary": execution["result"],
    }
