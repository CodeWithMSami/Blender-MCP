"""Scene, collection, and selection operations executed on Blender's main thread."""

import bpy

from .ops_common import (
    active_scene,
    collection_in_scene,
    get_collection,
    get_object,
    get_scene,
    object_summary,
)
from .validation import json_safe, optional_boolean, optional_text, text


def scene_summary(params):
    scene = get_scene(params.get("scene_name"))
    return {
        "scene": scene.name,
        "object_count": len(scene.objects),
        "render_resolution": [scene.render.resolution_x, scene.render.resolution_y],
    }


def list_scenes(params):
    scenes = []
    for scene in list(bpy.data.scenes)[:200]:
        scenes.append({
            "name": scene.name,
            "object_count": len(scene.objects),
            "is_active": scene == getattr(bpy.context, "scene", None),
            "camera": scene.camera.name if scene.camera else None,
            "frame_start": scene.frame_start,
            "frame_end": scene.frame_end,
            "frame_current": scene.frame_current,
            "render_engine": scene.render.engine,
        })
    return {"scenes": scenes, "active_scene": getattr(getattr(bpy.context, "scene", None), "name", None)}


def scene_details(params):
    scene = get_scene(params.get("scene_name"))
    render = scene.render
    counts = {}
    for obj in scene.objects:
        counts[obj.type] = counts.get(obj.type, 0) + 1
    return json_safe({
        "name": scene.name,
        "object_count": len(scene.objects),
        "object_counts_by_type": counts,
        "collections": sorted(collection.name for collection in scene.collection.children),
        "all_collections": sorted(collection.name for collection in bpy.data.collections),
        "camera": scene.camera.name if scene.camera else None,
        "world": scene.world.name if scene.world else None,
        "frame_start": scene.frame_start,
        "frame_end": scene.frame_end,
        "frame_current": scene.frame_current,
        "fps": getattr(render, "fps", None),
        "unit_system": getattr(scene.unit_settings, "system", None),
        "unit_scale": getattr(scene.unit_settings, "scale_length", None),
        "render": {
            "engine": render.engine,
            "resolution_x": render.resolution_x,
            "resolution_y": render.resolution_y,
            "resolution_percentage": render.resolution_percentage,
            "file_format": render.image_settings.file_format,
            "filepath": render.filepath,
        },
    })


def scene_inventory(params):
    objects_by_type = {}
    for obj in bpy.data.objects:
        objects_by_type[obj.type] = objects_by_type.get(obj.type, 0) + 1
    return json_safe({
        "scenes": [scene.name for scene in list(bpy.data.scenes)[:200]],
        "object_count": len(bpy.data.objects),
        "objects_by_type": objects_by_type,
        "collections": [collection.name for collection in list(bpy.data.collections)[:200]],
        "materials": [material.name for material in list(bpy.data.materials)[:200]],
        "meshes": len(bpy.data.meshes),
        "cameras": len(bpy.data.cameras),
        "lights": len(bpy.data.lights),
        "worlds": [world.name for world in list(bpy.data.worlds)[:200]],
        "actions": [action.name for action in list(bpy.data.actions)[:200]],
        "images": len(bpy.data.images),
        "libraries": [library.filepath for library in list(bpy.data.libraries)[:100]],
        "file_path": getattr(bpy.data, "filepath", ""),
    })


def list_collections(params):
    collections = []
    for collection in list(bpy.data.collections)[:200]:
        collections.append({
            "name": collection.name,
            "object_count": len(collection.objects),
            "objects": [obj.name for obj in list(collection.objects)[:100]],
            "children": sorted(child.name for child in collection.children),
        })
    scene = active_scene()
    collections.insert(0, {
        "name": scene.collection.name,
        "object_count": len(scene.collection.objects),
        "objects": [obj.name for obj in list(scene.collection.objects)[:100]],
        "children": sorted(child.name for child in scene.collection.children),
        "is_scene_master_collection": True,
    })
    return {"collections": collections}


def create_collection(params):
    name = text(params.get("name"), "name", 1, 128)
    scene = get_scene(params.get("scene_name"))
    if bpy.data.collections.get(name) is not None or name == scene.collection.name:
        raise ValueError("A collection named %r already exists." % name)
    parent_name = optional_text(params, "parent_name", default=None)
    if parent_name:
        parent = get_collection(parent_name, scene)
    else:
        parent = scene.collection
    collection = bpy.data.collections.new(name)
    parent.children.link(collection)
    return {"name": collection.name, "parent": parent.name}


def delete_collection(params):
    name = text(params.get("name"), "name", 1, 128)
    scene = get_scene(params.get("scene_name"))
    if scene.collection.name == name:
        raise ValueError("The scene master collection cannot be deleted.")
    collection = bpy.data.collections.get(name)
    if collection is None:
        raise ValueError("No collection named %r exists." % name)
    if not collection_in_scene(scene, collection):
        raise ValueError("Collection %r is not part of scene %r." % (name, scene.name))
    removed_objects = [obj.name for obj in collection.objects]
    bpy.data.collections.remove(collection)
    return {"removed": name, "unlinked_objects": removed_objects}


def move_object_to_collection(params):
    scene = get_scene(params.get("scene_name"))
    obj = get_object(params.get("object_name"), scene)
    collection = get_collection(params.get("collection_name"), scene)
    linked = False
    if collection.objects.get(obj.name) is None:
        collection.objects.link(obj)
        linked = True
    return {
        "object": obj.name,
        "collection": collection.name,
        "newly_linked": linked,
        "collections": sorted(item.name for item in obj.users_collection),
    }


def unlink_object_from_collection(params):
    scene = get_scene(params.get("scene_name"))
    obj = get_object(params.get("object_name"), scene)
    collection = get_collection(params.get("collection_name"), scene)
    if collection.objects.get(obj.name) is None:
        raise ValueError("Object %r is not linked to collection %r." % (obj.name, collection.name))
    collection.objects.unlink(obj)
    return {
        "object": obj.name,
        "collection": collection.name,
        "collections": sorted(item.name for item in obj.users_collection),
    }


def select_objects(params):
    names = params.get("names")
    if not isinstance(names, list) or len(names) > 200:
        raise ValueError("names must be a list of at most 200 object names.")
    scene = active_scene()
    deselect_others = optional_boolean(params, "deselect_others", default=True)
    active_name = optional_text(params, "active_name", default=None)
    objects = []
    seen = set()
    for raw_name in names:
        obj = get_object(raw_name, scene)
        if obj.name not in seen:
            seen.add(obj.name)
            objects.append(obj)
    active = get_object(active_name, scene) if active_name else (objects[-1] if objects else None)
    if deselect_others:
        for obj in scene.objects:
            try:
                obj.select_set(False)
            except RuntimeError:
                pass
    selected = []
    for obj in objects:
        obj.select_set(True)
        selected.append(obj.name)
    if active is not None:
        bpy.context.view_layer.objects.active = active
    return {"selected": selected, "active": getattr(getattr(bpy.context.view_layer.objects, "active", None), "name", None)}


def get_selected_objects(params):
    scene = active_scene()
    selected = []
    for obj in scene.objects:
        try:
            if obj.select_get():
                selected.append(object_summary(obj))
        except RuntimeError:
            pass
    active = getattr(getattr(bpy.context.view_layer.objects, "active", None), "name", None)
    return {"selected": selected, "active": active}
