"""Blender runtime version detection and compatibility wrappers."""

import contextlib
import platform
import sys

import bpy


def version_tuple():
    version = getattr(bpy.app, "version", (0, 0, 0))
    return tuple(int(part) for part in version[:3])


def version_string():
    return ".".join(str(part) for part in version_tuple())


def is_version_at_least(major, minor=0, patch=0):
    current = version_tuple()
    if len(current) < 3:
        current = tuple(current) + (0,) * (3 - len(current))
    return current >= (major, minor, patch)


def runtime_info():
    """Return runtime information used for capability detection and diagnostics."""
    return {
        "blender_version": version_string(),
        "blender_version_tuple": list(version_tuple()),
        "python_version": platform.python_version(),
        "platform": sys.platform,
        "binary_path": getattr(bpy.app, "binary_path", ""),
        "background": bool(getattr(bpy.app, "background", False)),
        "compatibility": {
            "temp_override": hasattr(bpy.context, "temp_override"),
            "eevee_next": is_version_at_least(4, 2, 0),
            "python_api": "3.9+" if is_version_at_least(3, 0, 0) else "unsupported",
        },
    }


@contextlib.contextmanager
def object_context(obj):
    """Temporarily activate an object for operators across Blender 3.x/4.x."""
    view_layer = bpy.context.view_layer
    previous_active = view_layer.objects.active
    previous_selection = [item for item in bpy.context.selected_objects]
    try:
        for item in list(bpy.context.selected_objects):
            try:
                item.select_set(False)
            except (AttributeError, RuntimeError):
                pass
        obj.select_set(True)
        view_layer.objects.active = obj
        if hasattr(bpy.context, "temp_override"):
            with bpy.context.temp_override(
                object=obj,
                active_object=obj,
                selected_objects=[obj],
                selected_editable_objects=[obj],
            ):
                yield
        else:
            yield
    finally:
        try:
            view_layer.objects.active = previous_active
            for item in previous_selection:
                if item is not None and item.name in bpy.data.objects:
                    item.select_set(True)
        except (AttributeError, RuntimeError, ReferenceError):
            pass


def ensure_object_mode():
    active = getattr(bpy.context, "object", None)
    if active is not None and getattr(active, "mode", "OBJECT") != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")


def active_engine_name():
    """Map the user-facing EEVEE alias to the engine name supported by this Blender line."""
    if is_version_at_least(4, 2, 0):
        return "BLENDER_EEVEE_NEXT"
    return "BLENDER_EEVEE"


def resolve_engine_name(engine):
    normalized = str(engine).strip()
    if normalized.upper() in {"EEVEE", "BLENDER_EEVEE"}:
        return active_engine_name()
    if normalized.upper() == "BLENDER_EEVEE_NEXT":
        return "BLENDER_EEVEE_NEXT" if is_version_at_least(4, 2, 0) else "BLENDER_EEVEE"
    return normalized


def find_node_input(node, names):
    """Find the first existing node input from a compatibility alias list."""
    if node is None:
        return None
    for name in names:
        socket = node.inputs.get(name)
        if socket is not None:
            return socket
    return None


def set_node_input(node, names, value):
    """Assign a value using the first compatible input name available."""
    socket = find_node_input(node, names)
    if socket is None:
        raise ValueError(
            "Node %r does not expose any of the compatible inputs: %s."
            % (getattr(node, "name", "?"), ", ".join(names))
        )
    if not hasattr(socket, "default_value"):
        raise ValueError("Node input %r is not configurable." % socket.name)
    try:
        socket.default_value = value
    except (TypeError, ValueError) as exc:
        raise ValueError("Invalid value for node input %r: %s" % (socket.name, exc)) from exc
    return socket


def call_operator_with_fallback(operators, names, kwargs_variants):
    """Call the first available operator and argument variant."""
    last_error = None
    for name in names:
        try:
            operator = operators
            for part in name.split("."):
                operator = getattr(operator, part)
        except AttributeError:
            continue
        for kwargs in kwargs_variants:
            try:
                return operator(**kwargs)
            except TypeError as exc:
                last_error = exc
            except (RuntimeError, ValueError) as exc:
                last_error = exc
                if "keyword" not in str(exc).lower():
                    raise
    if last_error is not None:
        raise last_error
    raise RuntimeError("No compatible Blender operator was found for: " + ", ".join(names))


def operator_exists(operators, dotted_name):
    try:
        operator = operators
        for part in dotted_name.split("."):
            operator = getattr(operator, part)
        return True
    except AttributeError:
        return False
