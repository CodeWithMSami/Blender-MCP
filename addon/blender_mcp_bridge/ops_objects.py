"""Object creation, transform, hierarchy, and lifecycle operations."""

import bpy

from .ops_common import active_scene, get_object, object_summary, rounded
from .validation import (
    number,
    optional_boolean,
    optional_text,
    optional_vector,
    text,
    vector,
)


def list_objects(params):
    scene = active_scene()
    return [
        {
            "name": obj.name,
            "type": obj.type,
            "location": rounded(obj.location),
            "rotation_euler": rounded(obj.rotation_euler),
            "scale": rounded(obj.scale),
        }
        for obj in scene.objects
    ]


def create_cube(params):
    scene = active_scene()
    name = text(params.get("name", "MCP Cube"), "name", 1, 128)
    size = number(params.get("size", 2.0), "size", 0.01, 1000.0)
    location = vector(params.get("location", [0, 0, 0]), "location")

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


def move_object(params):
    obj = get_object(params.get("name"))
    location = vector(params.get("location"), "location")
    obj.location = location
    return {"name": obj.name, "location": location}


def get_object_details(params):
    obj = get_object(params.get("name"))
    return object_summary(obj, include_details=True)


def set_object_transform(params):
    obj = get_object(params.get("name"))
    location = optional_vector(params, "location", default=None)
    rotation_euler = optional_vector(params, "rotation_euler", default=None)
    rotation_mode = optional_text(params, "rotation_mode", default=None, maximum=32)
    scale = optional_vector(params, "scale", default=None)
    if rotation_mode is not None:
        allowed = {"XYZ", "XZY", "YXZ", "YZX", "ZXY", "ZYX", "AXIS_ANGLE", "QUATERNION"}
        if rotation_mode not in allowed:
            raise ValueError("rotation_mode must be one of: " + ", ".join(sorted(allowed)))
    if scale is not None and any(component == 0.0 for component in scale):
        raise ValueError("scale components must be non-zero.")
    changed = []
    if location is not None:
        obj.location = location
        changed.append("location")
    if rotation_euler is not None:
        obj.rotation_euler = rotation_euler
        changed.append("rotation_euler")
    if rotation_mode is not None:
        obj.rotation_mode = rotation_mode
        changed.append("rotation_mode")
    if scale is not None:
        obj.scale = scale
        changed.append("scale")
    if not changed:
        raise ValueError("Provide at least one of location, rotation_euler, rotation_mode, or scale.")
    return {"object": obj.name, "changed": changed, "transform": object_summary(obj)}


def rename_object(params):
    obj = get_object(params.get("name"))
    new_name = text(params.get("new_name"), "new_name", 1, 128)
    existing = bpy.data.objects.get(new_name)
    if existing is not None and existing != obj:
        raise ValueError("An object named %r already exists." % new_name)
    old_name = obj.name
    obj.name = new_name
    return {"old_name": old_name, "new_name": obj.name, "type": obj.type}


def delete_object(params):
    obj = get_object(params.get("name"))
    name = obj.name
    object_type = obj.type
    bpy.data.objects.remove(obj, do_unlink=True)
    return {"removed": name, "type": object_type}


def duplicate_object(params):
    scene = active_scene()
    source = get_object(params.get("name"), scene)
    new_name = optional_text(params, "new_name", default=None)
    if new_name is not None and bpy.data.objects.get(new_name) is not None:
        raise ValueError("An object named %r already exists." % new_name)
    linked = optional_boolean(params, "linked", default=False)
    location = optional_vector(params, "location", default=None)
    duplicate = source.copy()
    copied_data = None
    try:
        if not linked and getattr(source, "data", None) is not None and hasattr(source.data, "copy"):
            copied_data = source.data.copy()
            duplicate.data = copied_data
        if new_name is not None:
            duplicate.name = new_name
        collections = list(source.users_collection) if hasattr(source, "users_collection") else []
        if collections:
            for collection in collections:
                collection.objects.link(duplicate)
        else:
            scene.collection.objects.link(duplicate)
        if location is not None:
            duplicate.location = location
    except Exception:
        try:
            bpy.data.objects.remove(duplicate, do_unlink=True)
        except (AttributeError, RuntimeError, TypeError, ValueError):
            pass
        if copied_data is not None:
            for collection_name in ("meshes", "curves", "lights", "cameras", "metaballs", "lattices"):
                collection = getattr(bpy.data, collection_name, None)
                if collection is not None and collection.get(getattr(copied_data, "name", "")) is copied_data:
                    try:
                        collection.remove(copied_data)
                    except (AttributeError, RuntimeError, TypeError, ValueError):
                        pass
                    break
        raise
    return {
        "source": source.name,
        "duplicate": duplicate.name,
        "linked_data": copied_data is None,
        "object": object_summary(duplicate),
    }


def set_object_visibility(params):
    obj = get_object(params.get("name"))
    updates = {}
    for key in ("hide_viewport", "hide_render", "hide_select"):
        value = optional_boolean(params, key, default=None)
        if value is not None:
            updates[key] = value
    if not updates:
        raise ValueError("Provide at least one of hide_viewport, hide_render, or hide_select.")
    for key, value in updates.items():
        setattr(obj, key, value)
    return {"object": obj.name, "changed": list(updates), "visibility": {
        "hide_viewport": bool(getattr(obj, "hide_viewport", False)),
        "hide_render": bool(getattr(obj, "hide_render", False)),
        "hide_select": bool(getattr(obj, "hide_select", False)),
    }}


def set_object_parent(params):
    obj = get_object(params.get("name"))
    parent_name = params.get("parent_name")
    if parent_name is None:
        obj.parent = None
        return {"object": obj.name, "parent": None}
    parent = get_object(parent_name)
    if parent == obj:
        raise ValueError("An object cannot be parented to itself.")
    ancestor = parent
    while ancestor is not None:
        if ancestor == obj:
            raise ValueError("Parenting would create a cycle in the object hierarchy.")
        ancestor = getattr(ancestor, "parent", None)
    keep_transform = optional_boolean(params, "keep_transform", default=True)
    if keep_transform:
        world_matrix = obj.matrix_world.copy()
        obj.parent = parent
        obj.matrix_world = world_matrix
    else:
        obj.parent = parent
    return {"object": obj.name, "parent": parent.name}
