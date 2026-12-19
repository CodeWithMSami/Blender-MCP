"""Shared Blender object, scene, and collection helpers for allow-listed operations."""

import bpy

from .validation import json_safe, text


def active_scene():
    scene = getattr(bpy.context, "scene", None)
    if scene is None:
        raise RuntimeError("No active Blender scene is available.")
    return scene


def get_scene(name=None):
    if name is None:
        return active_scene()
    name = text(name, "scene_name", 1, 128)
    scene = bpy.data.scenes.get(name)
    if scene is None:
        raise ValueError("No scene named %r exists." % name)
    return scene


def get_object(name, scene=None):
    name = text(name, "object_name", 1, 128)
    scene = scene or active_scene()
    obj = scene.objects.get(name)
    if obj is None:
        raise ValueError("No object named %r exists in the active scene." % name)
    return obj


def collection_in_scene(scene, collection):
    """Return whether a collection is the scene master or is linked below it."""
    if collection == scene.collection or collection.name == scene.collection.name:
        return True

    def visit(parent):
        for child in parent.children:
            if child == collection or child.name == collection.name:
                return True
            if visit(child):
                return True
        return False

    return visit(scene.collection)


def get_collection(name, scene=None):
    name = text(name, "collection_name", 1, 128)
    scene = scene or active_scene()
    if scene.collection.name == name:
        return scene.collection
    collection = bpy.data.collections.get(name)
    if collection is None:
        raise ValueError("No collection named %r exists." % name)
    if not collection_in_scene(scene, collection):
        raise ValueError("Collection %r is not part of scene %r." % (name, scene.name))
    return collection


def object_collections(obj):
    names = []
    try:
        for collection in obj.users_collection:
            names.append(collection.name)
    except (AttributeError, ReferenceError):
        pass
    return sorted(set(names))


def rounded(values, digits=6):
    try:
        return [round(float(value), digits) for value in values]
    except (TypeError, ValueError):
        return list(values)


def _is_selected(obj):
    try:
        return bool(obj.select_get())
    except (AttributeError, RuntimeError):
        return False


def object_summary(obj, include_details=False):
    summary = {
        "name": obj.name,
        "type": obj.type,
        "location": rounded(obj.location),
        "rotation_euler": rounded(obj.rotation_euler),
        "rotation_mode": getattr(obj, "rotation_mode", "XYZ"),
        "scale": rounded(obj.scale),
    }
    if include_details:
        summary.update({
            "dimensions": rounded(getattr(obj, "dimensions", [0, 0, 0])),
            "parent": obj.parent.name if getattr(obj, "parent", None) else None,
            "children": sorted(child.name for child in getattr(obj, "children", [])),
            "collections": object_collections(obj),
            "data": getattr(getattr(obj, "data", None), "name", None),
            "hide_viewport": bool(getattr(obj, "hide_viewport", False)),
            "hide_render": bool(getattr(obj, "hide_render", False)),
            "hide_select": bool(getattr(obj, "hide_select", False)),
            "selected": _is_selected(obj),
        })
        if obj.type == "MESH":
            summary["materials"] = [
                material.name if material is not None else None
                for material in getattr(obj.data, "materials", [])
            ]
            summary["modifiers"] = [
                {"name": modifier.name, "type": modifier.type}
                for modifier in getattr(obj, "modifiers", [])
            ]
        if obj.type == "LIGHT":
            data = obj.data
            summary["light"] = {
                "type": getattr(data, "type", None),
                "energy": getattr(data, "energy", None),
                "color": rounded(getattr(data, "color", [1, 1, 1])),
            }
        if obj.type == "CAMERA":
            data = obj.data
            summary["camera"] = {
                "lens": getattr(data, "lens", None),
                "sensor_width": getattr(data, "sensor_width", None),
                "type": getattr(data, "type", None),
            }
    return json_safe(summary)


def require_mesh_object(name, scene=None):
    obj = get_object(name, scene)
    if obj.type != "MESH" or getattr(obj, "data", None) is None:
        raise ValueError("Object %r is not a mesh object." % obj.name)
    return obj
