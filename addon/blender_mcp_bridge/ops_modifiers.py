"""Blender modifier inspection, configuration, apply, and removal operations."""

import math

import bpy

from .compat import ensure_object_mode, object_context
from .ops_common import get_object
from .validation import json_safe, mapping, optional_text, text


COMMON_MODIFIER_ATTRIBUTES = (
    "count",
    "relative_offset_displace",
    "constant_offset_displace",
    "use_constant_offset",
    "use_relative_offset",
    "width",
    "segments",
    "levels",
    "render_levels",
    "ratio",
    "strength",
    "mid_level",
    "thickness",
    "offset",
    "operation",
    "solver",
    "angle_limit",
    "use_axis",
    "factor",
    "iterations",
    "merge_threshold",
    "distance",
    "amount",
    "mode",
    "deform_method",
    "decimate_type",
    "use_collapse_triangulate",
    "link",
    "use_clamp",
    "use_mirror_merge",
    "split_angle",
    "solidify_mode",
    "use_even_offset",
    "use_rim",
    "material_offset",
    "use_only_vertices",
    "object",
    "target",
    "collection",
)


def _modifier(object_name, modifier_name):
    obj = get_object(object_name)
    name = text(modifier_name, "modifier_name", 1, 128)
    modifier = obj.modifiers.get(name)
    if modifier is None:
        raise ValueError("Object %r has no modifier named %r." % (obj.name, name))
    return obj, modifier


def _modifier_settings(modifier):
    settings = {}
    for attribute in sorted(set(COMMON_MODIFIER_ATTRIBUTES)):
        if hasattr(modifier, attribute):
            try:
                value = getattr(modifier, attribute)
                if hasattr(value, "name"):
                    value = value.name
                settings[attribute] = json_safe(value)
            except (AttributeError, ReferenceError, TypeError, ValueError):
                pass
    return settings


def _modifier_summary(modifier):
    return {
        "name": modifier.name,
        "type": modifier.type,
        "show_viewport": bool(getattr(modifier, "show_viewport", True)),
        "show_render": bool(getattr(modifier, "show_render", True)),
        "settings": _modifier_settings(modifier),
    }


def _validate_setting_value(value):
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, str):
        if len(value) > 1024 or "\x00" in value:
            raise ValueError("Modifier string settings must be at most 1024 characters without null bytes.")
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Modifier settings must contain finite numbers.")
        return value
    if isinstance(value, (list, tuple)):
        if len(value) > 16:
            raise ValueError("Modifier list settings may contain at most 16 values.")
        result = [_validate_setting_value(item) for item in value]
        if all(isinstance(item, (int, float)) and not isinstance(item, bool) for item in result):
            return tuple(result)
        return result
    raise ValueError("Modifier settings must be JSON-compatible scalar or vector values.")


def _snapshot_setting(value):
    if isinstance(value, (str, bytes)) or not hasattr(value, "__iter__"):
        return value
    try:
        return list(value)
    except TypeError:
        return value


def _apply_settings(obj, modifier, raw_settings):
    settings = mapping(raw_settings, "settings")
    if len(settings) > 64:
        raise ValueError("settings may contain at most 64 entries.")
    unknown = []
    for key in settings:
        if (
            not isinstance(key, str)
            or not key
            or key.startswith("_")
            or key in {"rna_type", "name", "type"}
        ):
            raise ValueError("Invalid modifier setting name: %r" % (key,))
        if not hasattr(modifier, key):
            unknown.append(key)
    if unknown:
        raise ValueError(
            "Modifier %r does not support settings: %s" % (modifier.name, ", ".join(sorted(unknown)))
        )
    validated = {}
    for key, value in settings.items():
        if key in ("object", "target") and isinstance(value, str):
            target = get_object(value)
            validated[key] = target
        elif key == "collection" and isinstance(value, str):
            collection = bpy.data.collections.get(value)
            if collection is None:
                raise ValueError("No collection named %r exists." % value)
            validated[key] = collection
        else:
            validated[key] = _validate_setting_value(value)
    previous = {}
    applied = []
    current_key = None
    try:
        for key, value in validated.items():
            current_key = key
            previous[key] = _snapshot_setting(getattr(modifier, key))
            setattr(modifier, key, value)
            applied.append(key)
    except (AttributeError, TypeError, ValueError) as exc:
        rollback_keys = list(reversed(applied))
        if current_key in previous and current_key not in applied:
            rollback_keys.insert(0, current_key)
        for key in rollback_keys:
            try:
                setattr(modifier, key, previous[key])
            except (AttributeError, TypeError, ValueError):
                pass
        raise ValueError("Could not set modifier setting %r: %s" % (current_key, exc)) from exc
    return sorted(validated)


def list_modifiers(params):
    obj = get_object(params.get("object_name", params.get("name")))
    return {"object": obj.name, "modifiers": [_modifier_summary(modifier) for modifier in obj.modifiers]}


def add_modifier(params):
    obj = get_object(params.get("object_name", params.get("name")))
    modifier_type = text(params.get("modifier_type"), "modifier_type", 1, 64).upper()
    name = optional_text(params, "name", default=None, maximum=128)
    if name is not None and obj.modifiers.get(name) is not None:
        raise ValueError("Object %r already has a modifier named %r." % (obj.name, name))
    try:
        modifier = obj.modifiers.new(name=name or modifier_type.title(), type=modifier_type)
    except (RuntimeError, TypeError, ValueError) as exc:
        raise ValueError("Could not add modifier type %r: %s" % (modifier_type, exc)) from exc
    if modifier is None:
        raise ValueError("Blender did not create modifier type %r." % modifier_type)
    changed = []
    if params.get("settings") is not None:
        try:
            changed = _apply_settings(obj, modifier, params.get("settings"))
        except Exception:
            try:
                obj.modifiers.remove(modifier)
            except (AttributeError, RuntimeError, TypeError, ValueError):
                pass
            raise
    return {"object": obj.name, "modifier": _modifier_summary(modifier), "settings_changed": changed}


def set_modifier_settings(params):
    obj, modifier = _modifier(params.get("object_name", params.get("name")), params.get("modifier_name"))
    changed = _apply_settings(obj, modifier, params.get("settings"))
    return {"object": obj.name, "modifier": _modifier_summary(modifier), "settings_changed": changed}


def apply_modifier(params):
    obj, modifier = _modifier(params.get("object_name", params.get("name")), params.get("modifier_name"))
    modifier_name = modifier.name
    ensure_object_mode()
    try:
        with object_context(obj):
            result = bpy.ops.object.modifier_apply(modifier=modifier_name)
    except (RuntimeError, TypeError, ValueError) as exc:
        raise RuntimeError("Could not apply modifier %r on %r: %s" % (modifier_name, obj.name, exc)) from exc
    if "FINISHED" not in getattr(result, "__iter__", lambda: [])():
        raise RuntimeError("Blender did not apply modifier %r on %r." % (modifier_name, obj.name))
    return {
        "object": obj.name,
        "applied": modifier_name,
        "modifiers": [item.name for item in obj.modifiers],
    }


def remove_modifier(params):
    obj, modifier = _modifier(params.get("object_name", params.get("name")), params.get("modifier_name"))
    name = modifier.name
    obj.modifiers.remove(modifier)
    return {"object": obj.name, "removed": name, "modifiers": [item.name for item in obj.modifiers]}
