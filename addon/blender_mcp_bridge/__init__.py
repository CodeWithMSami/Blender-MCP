"""Blender add-on that runs a persistent, locally managed MCP bridge."""

import json
import math
import os
import queue
import socket
import threading
import time
import traceback
from typing import Optional

import bpy
from bpy.props import BoolProperty


bl_info = {
    "name": "Blender MCP Bridge",
    "author": "Blender MCP project",
    "version": (0, 2, 2),
    "blender": (3, 0, 0),
    "location": "3D View > Sidebar > MCP",
    "description": "Run and manage the local Blender MCP bridge",
    "category": "Interface",
}

HOST = "127.0.0.1"
DEFAULT_PORT = 9876
SETTINGS = {
    "auto_run": True,
    "keep_alive": True,
}
STATE = {
    "desired_running": False,
    "status": "Stopped",
    "error": "",
    "loading_settings": False,
    "next_retry": 0.0,
}

_jobs = queue.Queue()
_server_socket: Optional[socket.socket] = None
_server_thread: Optional[threading.Thread] = None
_stopping = threading.Event()
_settings_path = ""


def _settings_file_path():
    config_dir = bpy.utils.user_resource("CONFIG")
    folder = os.path.join(config_dir, "blender_mcp_bridge")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "mcp-settings.json")


def _load_settings():
    global _settings_path
    _settings_path = _settings_file_path()
    loaded = dict(SETTINGS)
    try:
        with open(_settings_path, "r", encoding="utf-8") as settings_file:
            saved = json.load(settings_file)
        if isinstance(saved, dict):
            loaded["auto_run"] = bool(saved.get("auto_run", loaded["auto_run"]))
            loaded["keep_alive"] = bool(saved.get("keep_alive", loaded["keep_alive"]))
    except FileNotFoundError:
        pass
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        print(f"Blender MCP Bridge could not read settings: {exc}")
    SETTINGS.update(loaded)
    _save_settings()
    return loaded


def _save_settings():
    if not _settings_path:
        return
    temporary_path = _settings_path + ".tmp"
    try:
        with open(temporary_path, "w", encoding="utf-8") as settings_file:
            json.dump(SETTINGS, settings_file, indent=2, sort_keys=True)
            settings_file.write("\n")
        os.replace(temporary_path, _settings_path)
    except OSError as exc:
        STATE["error"] = f"Could not save settings: {exc}"
        print(f"Blender MCP Bridge: {STATE['error']}")


def _get_preferences(context=None):
    context = context or bpy.context
    addon = context.preferences.addons.get(__package__)
    return addon.preferences if addon else None


def _sync_preferences_from_file():
    prefs = _get_preferences()
    if not prefs:
        return
    STATE["loading_settings"] = True
    try:
        prefs.auto_run = SETTINGS["auto_run"]
        prefs.keep_alive = SETTINGS["keep_alive"]
    finally:
        STATE["loading_settings"] = False


def _preferences_changed(self, context):
    if STATE["loading_settings"]:
        return
    SETTINGS["auto_run"] = bool(self.auto_run)
    SETTINGS["keep_alive"] = bool(self.keep_alive)
    _save_settings()
    if self.auto_run and not STATE["desired_running"]:
        STATE["desired_running"] = True
        STATE["next_retry"] = 0.0
        try:
            _start_server()
        except OSError as exc:
            STATE["error"] = str(exc)


def _vector(value, label):
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError(f"{label} must contain exactly three numbers.")
    vector = [float(component) for component in value]
    if not all(math.isfinite(component) for component in vector):
        raise ValueError(f"{label} must contain finite numbers.")
    if any(abs(component) > 1_000_000 for component in vector):
        raise ValueError(f"{label} components must be within +/- 1,000,000.")
    return vector


def _handle(method, params):
    scene = bpy.context.scene

    if method == "scene_summary":
        return {
            "scene": scene.name,
            "object_count": len(scene.objects),
            "render_resolution": [scene.render.resolution_x, scene.render.resolution_y],
        }

    if method == "list_objects":
        return [
            {
                "name": obj.name,
                "type": obj.type,
                "location": [round(float(v), 6) for v in obj.location],
                "rotation_euler": [round(float(v), 6) for v in obj.rotation_euler],
                "scale": [round(float(v), 6) for v in obj.scale],
            }
            for obj in scene.objects
        ]

    if method == "create_cube":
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

    if method == "move_object":
        name = str(params.get("name", ""))
        obj = scene.objects.get(name)
        if obj is None:
            raise ValueError(f"No object named {name!r} exists in the active scene.")
        location = _vector(params.get("location"), "location")
        obj.location = location
        return {"name": obj.name, "location": location}

    raise ValueError(f"Unsupported bridge method: {method!r}")


def _run_job(job):
    try:
        job["result"] = _handle(job["method"], job["params"])
    except Exception as exc:
        job["error"] = f"{type(exc).__name__}: {exc}"
        traceback.print_exc()
    finally:
        job["done"].set()


def _serve_client(conn):
    with conn:
        conn.settimeout(2)
        data = bytearray()
        try:
            while not data.endswith(b"\n"):
                block = conn.recv(65536)
                if not block:
                    return
                data.extend(block)
                if len(data) > 1_000_000:
                    return
            request = json.loads(data)
            request_id = request.get("id")
            method = request.get("method")
            params = request.get("params", {})
            if not isinstance(request_id, str) or not isinstance(method, str) or not isinstance(params, dict):
                return
            job = {"method": method, "params": params, "done": threading.Event()}
            _jobs.put(job)
            if not job["done"].wait(25):
                response = {"id": request_id, "error": "Timed out waiting for Blender's main thread."}
            elif "error" in job:
                response = {"id": request_id, "error": job["error"]}
            else:
                response = {"id": request_id, "result": job["result"]}
            conn.sendall((json.dumps(response, separators=(",", ":")) + "\n").encode())
        except Exception as exc:
            try:
                conn.sendall((json.dumps({"error": f"{type(exc).__name__}: {exc}"}) + "\n").encode())
            except OSError:
                pass


def _server_loop(sock):
    while not _stopping.is_set():
        try:
            conn, _address = sock.accept()
        except socket.timeout:
            continue
        except OSError:
            break
        _serve_client(conn)


def _start_server():
    global _server_socket, _server_thread
    if _server_thread and _server_thread.is_alive():
        STATE["status"] = f"Running on {HOST}:{DEFAULT_PORT}"
        return

    _stopping.clear()
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind((HOST, DEFAULT_PORT))
        sock.listen(8)
        sock.settimeout(0.5)
    except OSError as exc:
        sock.close()
        STATE["status"] = "Start failed"
        STATE["error"] = str(exc)
        raise

    _server_socket = sock
    _server_thread = threading.Thread(target=_server_loop, args=(sock,), name="BlenderMCPBridge", daemon=True)
    _server_thread.start()
    STATE["status"] = f"Running on {HOST}:{DEFAULT_PORT}"
    STATE["error"] = ""


def _stop_server():
    global _server_socket, _server_thread
    _stopping.set()
    if _server_socket:
        try:
            _server_socket.close()
        except OSError:
            pass
    if _server_thread and _server_thread.is_alive():
        _server_thread.join(timeout=1)
    _server_socket = None
    _server_thread = None
    STATE["status"] = "Stopped"


def _manager_tick():
    if STATE["desired_running"] and (not _server_thread or not _server_thread.is_alive()):
        STATE["status"] = "Stopped"
        if SETTINGS["keep_alive"] and not _stopping.is_set():
            now = time.monotonic()
            if now >= STATE["next_retry"]:
                STATE["next_retry"] = now + 2.0
                try:
                    _start_server()
                except OSError as exc:
                    STATE["error"] = str(exc)
                    print(f"Blender MCP Bridge is retrying: {exc}")

    while True:
        try:
            job = _jobs.get_nowait()
        except queue.Empty:
            break
        _run_job(job)

    return 0.1


def _register_manager():
    if not bpy.app.timers.is_registered(_manager_tick):
        bpy.app.timers.register(_manager_tick, first_interval=0.1, persistent=True)


class BLENDERMCP_AddonPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    auto_run: BoolProperty(
        name="Run when enabled",
        description="Start the Blender listener whenever this add-on is enabled",
        default=True,
        update=_preferences_changed,
    )
    keep_alive: BoolProperty(
        name="Keep alive and restart",
        description="Restart the listener if it stops unexpectedly",
        default=True,
        update=_preferences_changed,
    )
    def draw(self, context):
        layout = self.layout
        layout.prop(self, "auto_run")
        layout.prop(self, "keep_alive")
        _draw_controls(layout, context)
        if _settings_path:
            layout.label(text="Saved in Blender user config: mcp-settings.json", icon="FILE_TEXT")


class BLENDERMCP_PT_panel(bpy.types.Panel):
    bl_label = "Blender MCP Bridge"
    bl_idname = "BLENDERMCP_PT_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "MCP"

    def draw(self, context):
        layout = self.layout
        prefs = _get_preferences(context)
        layout.label(text=STATE["status"], icon="CHECKMARK" if _server_thread and _server_thread.is_alive() else "ERROR")
        if STATE["error"]:
            layout.label(text=STATE["error"][:90], icon="INFO")
        if prefs:
            box = layout.box()
            box.prop(prefs, "auto_run")
            box.prop(prefs, "keep_alive")
        _draw_controls(layout, context)


def _draw_controls(layout, context):
    row = layout.row(align=True)
    if _server_thread and _server_thread.is_alive():
        row.operator("blender_mcp_bridge.stop", text="Stop", icon="PAUSE")
    else:
        row.operator("blender_mcp_bridge.start", text="Run", icon="PLAY")
    row.operator("blender_mcp_bridge.restart", text="Restart", icon="FILE_REFRESH")
    row.operator("blender_mcp_bridge.open_preferences", text="Settings", icon="PREFERENCES")


class BLENDERMCP_OT_start(bpy.types.Operator):
    bl_idname = "blender_mcp_bridge.start"
    bl_label = "Run Blender MCP Bridge"

    def execute(self, context):
        STATE["desired_running"] = True
        STATE["next_retry"] = 0.0
        try:
            _start_server()
        except OSError as exc:
            self.report({"ERROR"}, f"Could not start bridge: {exc}")
            return {"CANCELLED"}
        _register_manager()
        return {"FINISHED"}


class BLENDERMCP_OT_stop(bpy.types.Operator):
    bl_idname = "blender_mcp_bridge.stop"
    bl_label = "Stop Blender MCP Bridge"

    def execute(self, context):
        STATE["desired_running"] = False
        _stop_server()
        return {"FINISHED"}


class BLENDERMCP_OT_restart(bpy.types.Operator):
    bl_idname = "blender_mcp_bridge.restart"
    bl_label = "Restart Blender MCP Bridge"

    def execute(self, context):
        STATE["desired_running"] = True
        STATE["next_retry"] = 0.0
        _stop_server()
        try:
            _start_server()
        except OSError as exc:
            self.report({"ERROR"}, f"Could not restart bridge: {exc}")
            _register_manager()
            return {"CANCELLED"}
        _register_manager()
        self.report({"INFO"}, STATE["status"])
        return {"FINISHED"}


class BLENDERMCP_OT_open_preferences(bpy.types.Operator):
    bl_idname = "blender_mcp_bridge.open_preferences"
    bl_label = "Open Add-on Preferences"

    def execute(self, context):
        bpy.ops.screen.userpref_show("INVOKE_DEFAULT")
        return {"FINISHED"}


_CLASSES = (
    BLENDERMCP_AddonPreferences,
    BLENDERMCP_PT_panel,
    BLENDERMCP_OT_start,
    BLENDERMCP_OT_stop,
    BLENDERMCP_OT_restart,
    BLENDERMCP_OT_open_preferences,
)


def register():
    global _settings_path
    _load_settings()
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    _sync_preferences_from_file()
    _stopping.clear()
    STATE["desired_running"] = bool(SETTINGS["auto_run"])
    STATE["status"] = "Starting" if STATE["desired_running"] else "Stopped"
    _register_manager()
    if STATE["desired_running"]:
        try:
            _start_server()
        except OSError as exc:
            STATE["error"] = str(exc)
            print(f"Blender MCP Bridge will retry: {exc}")


def unregister():
    STATE["desired_running"] = False
    _stop_server()
    if bpy.app.timers.is_registered(_manager_tick):
        bpy.app.timers.unregister(_manager_tick)
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
