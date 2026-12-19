"""Blender add-on that runs a persistent, locally managed MCP bridge."""

import queue
import socket
import threading
import time
import traceback
from typing import Optional

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from .operations import handle_request
from . import protocol as addon_protocol
from . import settings as addon_settings
from .settings import SETTINGS, STATE, load_settings, save_settings


bl_info = {
    "name": "Blender MCP Bridge",
    "author": "Blender MCP project",
    "version": (0, 6, 0),
    "blender": (3, 0, 0),
    "location": "3D View > Sidebar > MCP",
    "description": "Run and manage the local Blender MCP bridge",
    "category": "Interface",
}

HOST = "127.0.0.1"
DEFAULT_PORT = 9876
MAX_CLIENT_WORKERS = 16

_jobs = queue.Queue()
_server_socket: Optional[socket.socket] = None
_server_thread: Optional[threading.Thread] = None
_stopping = threading.Event()
_client_slots = threading.BoundedSemaphore(MAX_CLIENT_WORKERS)
_settings_path = ""
_bind_host = HOST
_bind_port = DEFAULT_PORT


def _configured_bind_address():
    host = SETTINGS.get("host") or HOST
    port = SETTINGS.get("port") or DEFAULT_PORT
    return str(host), int(port)


def _load_settings():
    global _settings_path
    # Keep startup compatible if Blender retained an older settings.py during an update.
    defaults = getattr(addon_settings, "DEFAULT_SETTINGS", None)
    if isinstance(defaults, dict):
        defaults.setdefault("allow_background_python", False)
    SETTINGS.setdefault("allow_background_python", False)
    load_settings()
    SETTINGS.setdefault("allow_background_python", False)
    _settings_path = addon_settings.settings_path
    return dict(SETTINGS)


def _save_settings():
    save_settings()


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
        prefs.allow_python_execution = SETTINGS["allow_python_execution"]
        prefs.allow_background_python = SETTINGS.get("allow_background_python", False)
        prefs.server_host = SETTINGS.get("host", HOST)
        prefs.server_port = int(SETTINGS.get("port", DEFAULT_PORT))
        prefs.connect_timeout_seconds = int(SETTINGS.get("connect_timeout_seconds", 15))
        prefs.response_timeout_seconds = int(SETTINGS.get("response_timeout_seconds", 30))
        prefs.main_thread_timeout_seconds = int(SETTINGS.get("main_thread_timeout_seconds", 25))
        prefs.retry_attempts = int(SETTINGS.get("retry_attempts", 1))
    finally:
        STATE["loading_settings"] = False


def _preferences_changed(self, context):
    if STATE["loading_settings"]:
        return
    previous_host, previous_port = _configured_bind_address()
    SETTINGS["auto_run"] = bool(self.auto_run)
    SETTINGS["keep_alive"] = bool(self.keep_alive)
    SETTINGS["allow_python_execution"] = bool(self.allow_python_execution)
    SETTINGS["allow_background_python"] = bool(self.allow_background_python)
    host = str(getattr(self, "server_host", HOST)).strip()
    SETTINGS["host"] = host[:255] if host else HOST
    port = getattr(self, "server_port", DEFAULT_PORT)
    SETTINGS["port"] = int(port) if 1 <= int(port) <= 65535 else DEFAULT_PORT
    for key in (
        "connect_timeout_seconds",
        "response_timeout_seconds",
        "main_thread_timeout_seconds",
        "retry_attempts",
    ):
        value = getattr(self, key, SETTINGS.get(key))
        if isinstance(value, int) and not isinstance(value, bool):
            SETTINGS[key] = value
    _save_settings()
    if self.auto_run and not STATE["desired_running"]:
        STATE["desired_running"] = True
        STATE["next_retry"] = 0.0
        try:
            _start_server()
        except OSError as exc:
            STATE["error"] = str(exc)
    elif (
        _server_thread
        and _server_thread.is_alive()
        and (previous_host, previous_port) != _configured_bind_address()
    ):
        _stop_server()
        STATE["desired_running"] = True
        try:
            _start_server()
        except OSError as exc:
            STATE["error"] = str(exc)


def _handle(method, params):
    return handle_request(method, params)


def _run_job(job):
    try:
        job["result"] = _handle(job["method"], job["params"])
    except Exception as exc:
        job["error"] = f"{type(exc).__name__}: {exc}"
        traceback.print_exc()
    finally:
        job["done"].set()


def _serve_client(conn):
    request_id = None
    with conn:
        try:
            conn.settimeout(5)
            data = bytearray()
            while not data.endswith(b"\n"):
                block = conn.recv(65536)
                if not block:
                    return
                data.extend(block)
                if len(data) > 1_000_000:
                    raise ValueError("Request exceeds the 1 MB protocol limit.")
            required_protocol_exports = ("decode_request", "encode_response", "verify_token")
            missing_exports = [name for name in required_protocol_exports if not callable(getattr(addon_protocol, name, None))]
            if missing_exports:
                raise RuntimeError(
                    "Blender MCP add-on protocol is out of date or mixed; missing: "
                    + ", ".join(missing_exports)
                    + ". Reinstall the matching Blender MCP archive and restart Blender."
                )
            request_id, method, params, token = addon_protocol.decode_request(bytes(data).rstrip(b"\n"))
            if not addon_protocol.verify_token(token, SETTINGS.get("auth_token", "")):
                conn.sendall(addon_protocol.encode_response(request_id, error="PermissionError: Authentication failed."))
                return
            job = {"method": method, "params": params, "done": threading.Event(), "expired": False}
            _jobs.put(job)
            timeout = float(SETTINGS.get("main_thread_timeout_seconds", 25))
            if not job["done"].wait(timeout):
                job["expired"] = True
                encoded = addon_protocol.encode_response(request_id, error="Timed out waiting for Blender's main thread.")
            elif "error" in job:
                encoded = addon_protocol.encode_response(request_id, error=job["error"])
            else:
                try:
                    encoded = addon_protocol.encode_response(request_id, result=job["result"])
                except (TypeError, ValueError) as exc:
                    encoded = addon_protocol.encode_response(
                        request_id,
                        error=f"SerializationError: Bridge result is not valid JSON: {exc}",
                    )
            conn.sendall(encoded)
        except Exception as exc:
            try:
                conn.sendall(
                    addon_protocol.encode_response(request_id, error=f"{type(exc).__name__}: {exc}")
                )
            except OSError:
                pass


def _run_client_worker(conn):
    try:
        _serve_client(conn)
    finally:
        _client_slots.release()


def _server_loop(sock):
    while not _stopping.is_set():
        try:
            conn, _address = sock.accept()
        except socket.timeout:
            continue
        except OSError:
            break
        if not _client_slots.acquire(blocking=False):
            try:
                conn.close()
            except OSError:
                pass
            continue
        worker = threading.Thread(
            target=_run_client_worker,
            args=(conn,),
            name="BlenderMCPClient",
            daemon=True,
        )
        try:
            worker.start()
        except RuntimeError:
            _client_slots.release()
            try:
                conn.close()
            except OSError:
                pass


def _start_server():
    global _server_socket, _server_thread, _bind_host, _bind_port
    if _server_thread and _server_thread.is_alive():
        STATE["status"] = f"Running on {_bind_host}:{_bind_port}"
        return

    _stopping.clear()
    host, port = _configured_bind_address()
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind((host, port))
        sock.listen(16)
        sock.settimeout(0.5)
    except OSError as exc:
        sock.close()
        STATE["status"] = "Start failed"
        STATE["error"] = str(exc)
        raise

    _bind_host, _bind_port = host, port
    _server_socket = sock
    _server_thread = threading.Thread(target=_server_loop, args=(sock,), name="BlenderMCPBridge", daemon=True)
    _server_thread.start()
    STATE["status"] = f"Running on {host}:{port}"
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
        if job.get("expired"):
            job["result"] = None
            job["error"] = "Timed out waiting for Blender's main thread."
            job["done"].set()
            continue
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
    allow_python_execution: BoolProperty(
        name="Allow Python execution",
        description="Allow MCP clients to run arbitrary Python inside Blender; code is unsandboxed and can modify or delete files and scene data",
        default=False,
        update=_preferences_changed,
    )
    allow_background_python: BoolProperty(
        name="Allow background Python",
        description="Allow MCP clients to run arbitrary Python in separate background Blender processes; code is unsandboxed and can modify files and blend data",
        default=False,
        update=_preferences_changed,
    )
    server_host: StringProperty(
        name="Host",
        description="Loopback host address for the bridge listener; keep 127.0.0.1 for local-only access",
        default="127.0.0.1",
        maxlen=255,
        update=_preferences_changed,
    )
    server_port: IntProperty(
        name="Port",
        description="TCP port for the local MCP bridge listener",
        default=9876,
        min=1,
        max=65535,
        update=_preferences_changed,
    )
    connect_timeout_seconds: IntProperty(
        name="Connect timeout (seconds)",
        description="How long the MCP client waits when connecting to Blender",
        default=15,
        min=1,
        max=300,
        update=_preferences_changed,
    )
    response_timeout_seconds: IntProperty(
        name="Response timeout (seconds)",
        description="How long the MCP client waits for a response from Blender",
        default=30,
        min=1,
        max=3600,
        update=_preferences_changed,
    )
    main_thread_timeout_seconds: IntProperty(
        name="Main-thread timeout (seconds)",
        description="How long the add-on waits for Blender's main thread to execute a queued operation",
        default=25,
        min=1,
        max=3600,
        update=_preferences_changed,
    )
    retry_attempts: IntProperty(
        name="Connection retries",
        description="Number of additional connection attempts by the MCP client",
        default=1,
        min=0,
        max=5,
        update=_preferences_changed,
    )

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "auto_run")
        layout.prop(self, "keep_alive")
        layout.prop(self, "allow_python_execution")
        layout.prop(self, "allow_background_python")
        connection = layout.box()
        connection.label(text="Connection")
        row = connection.row()
        row.prop(self, "server_host")
        row.prop(self, "server_port")
        row = connection.row()
        row.prop(self, "connect_timeout_seconds")
        row.prop(self, "response_timeout_seconds")
        row = connection.row()
        row.prop(self, "main_thread_timeout_seconds")
        row.prop(self, "retry_attempts")
        _draw_controls(layout, context)
        if _settings_path:
            layout.label(text="Saved in shared config: blender_mcp_bridge/mcp-settings.json", icon="FILE_TEXT")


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
            box.prop(prefs, "allow_python_execution")
            box.prop(prefs, "allow_background_python")
            box.label(text=f"Listener address: {_bind_host}:{_bind_port}")
            box.label(text="Authentication token: stored in shared settings")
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
    _configured_bind_address()
    for cls in _CLASSES:
        try:
            if hasattr(cls, "is_registered") and cls.is_registered:
                continue
        except (AttributeError, RuntimeError):
            pass
        try:
            bpy.utils.register_class(cls)
        except RuntimeError as exc:
            if "already registered" not in str(exc).lower():
                raise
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
        try:
            if hasattr(cls, "is_registered") and not cls.is_registered:
                continue
        except (AttributeError, RuntimeError):
            pass
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError as exc:
            message = str(exc).lower()
            if "missing bl_rna" not in message and "not registered" not in message:
                raise
