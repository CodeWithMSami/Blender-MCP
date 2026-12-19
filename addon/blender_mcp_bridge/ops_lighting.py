"""Light, camera, aiming, and world configuration operations."""

import math

import bpy
from mathutils import Vector

from .compat import find_node_input
from .ops_common import active_scene, get_object, object_summary, rounded
from .validation import (
    color,
    json_safe,
    optional_boolean,
    optional_color,
    optional_number,
    optional_text,
    optional_vector,
    text,
    vector,
)


def _light_object(name):
    obj = get_object(name)
    if obj.type != "LIGHT" or getattr(obj, "data", None) is None:
        raise ValueError("Object %r is not a light." % obj.name)
    return obj


def _camera_object(name):
    obj = get_object(name)
    if obj.type != "CAMERA" or getattr(obj, "data", None) is None:
        raise ValueError("Object %r is not a camera." % obj.name)
    return obj


def _light_size_attribute(data):
    light_type = getattr(data, "type", None)
    if light_type == "AREA":
        candidates = ("size",)
    elif light_type in {"POINT", "SPOT"}:
        candidates = ("shadow_soft_size", "radius")
    elif light_type == "SUN":
        candidates = ("angle",)
    else:
        candidates = ("size", "shadow_soft_size", "radius", "angle")
    for attribute in candidates:
        if hasattr(data, attribute):
            return attribute
    return None


def _light_size(data):
    attribute = _light_size_attribute(data)
    return getattr(data, attribute) if attribute is not None else None


def _set_light_size(data, value):
    if getattr(data, "type", None) == "SUN" and value > math.pi:
        raise ValueError("size for SUN lights is an angular diameter in radians and must be at most pi.")
    attribute = _light_size_attribute(data)
    if attribute is None:
        raise ValueError("Light type %r does not support a size property." % getattr(data, "type", "?"))
    setattr(data, attribute, value)
    return attribute


def _light_summary(obj):
    data = obj.data
    return json_safe({
        "object": object_summary(obj),
        "light_type": getattr(data, "type", None),
        "energy": getattr(data, "energy", None),
        "color": rounded(getattr(data, "color", [1, 1, 1])),
        "size": _light_size(data),
        "spot_size": getattr(data, "spot_size", None),
        "spot_blend": getattr(data, "spot_blend", None),
        "use_shadow": getattr(data, "use_shadow", None),
    })


def _camera_summary(obj):
    data = obj.data
    scene = active_scene()
    return json_safe({
        "object": object_summary(obj),
        "camera_type": getattr(data, "type", None),
        "lens": getattr(data, "lens", None),
        "sensor_width": getattr(data, "sensor_width", None),
        "sensor_fit": getattr(data, "sensor_fit", None),
        "ortho_scale": getattr(data, "ortho_scale", None),
        "clip_start": getattr(data, "clip_start", None),
        "clip_end": getattr(data, "clip_end", None),
        "is_active": scene.camera == obj,
    })


def _aim_rotation(location, target):
    direction = Vector(target) - Vector(location)
    if direction.length <= 1e-12:
        raise ValueError("Camera location and target point must be different.")
    return [float(value) for value in direction.to_track_quat("-Z", "Y").to_euler()]


def _target_point(params, camera=None):
    target_object_name = optional_text(params, "target_object", default=None)
    target_point = optional_vector(params, "target_point", default=None)
    if target_object_name is not None and target_point is not None:
        raise ValueError("Provide target_object or target_point, not both.")
    if target_object_name is not None:
        target = get_object(target_object_name)
        return [float(value) for value in target.matrix_world.translation]
    if target_point is not None:
        return target_point
    raise ValueError("Provide either target_object or target_point.")


def list_lights(params):
    scene = active_scene()
    lights = [_light_summary(obj) for obj in scene.objects if obj.type == "LIGHT"]
    return {"lights": lights, "count": len(lights)}


def create_light(params):
    scene = active_scene()
    name = text(params.get("name"), "name", 1, 128)
    if bpy.data.objects.get(name) is not None:
        raise ValueError("An object named %r already exists." % name)
    light_type = text(params.get("light_type", "POINT"), "light_type", 1, 16).upper()
    if light_type not in {"POINT", "SUN", "SPOT", "AREA"}:
        raise ValueError("light_type must be POINT, SUN, SPOT, or AREA.")
    location = vector(params.get("location", [0, 0, 0]), "location")
    rotation_euler = vector(params.get("rotation_euler", [0, 0, 0]), "rotation_euler")
    default_energy = {"SUN": 3.0, "POINT": 1000.0, "SPOT": 1000.0, "AREA": 1000.0}[light_type]
    energy = optional_number(params, "energy", default=default_energy, minimum=0.0, maximum=1e9)
    rgb = color(optional_color(params, "color", default=[1.0, 1.0, 1.0]), "color")[:3]
    size = optional_number(params, "size", default=None, minimum=0.0001, maximum=100000.0)
    if size is not None and light_type == "SUN" and size > math.pi:
        raise ValueError("size for SUN lights is an angular diameter in radians and must be at most pi.")
    spot_size = None
    spot_blend = None
    if light_type == "SPOT":
        spot_size = optional_number(params, "spot_size", default=math.radians(45.0), minimum=1e-4, maximum=math.pi)
        spot_blend = optional_number(params, "spot_blend", default=0.15, minimum=0.0, maximum=1.0)

    data = bpy.data.lights.new(name, light_type)
    data.energy = energy
    data.color = rgb
    if size is not None:
        _set_light_size(data, size)
    if light_type == "SPOT":
        data.spot_size = spot_size
        data.spot_blend = spot_blend
    obj = bpy.data.objects.new(name=name, data=data)
    scene.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = rotation_euler
    return _light_summary(obj)


def configure_light(params):
    obj = _light_object(params.get("name"))
    data = obj.data
    energy = optional_number(params, "energy", default=None, minimum=0.0, maximum=1e9)
    new_color = optional_color(params, "color", default=None)
    size = optional_number(params, "size", default=None, minimum=0.0001, maximum=100000.0)
    if size is not None:
        if _light_size_attribute(data) is None:
            raise ValueError("Light type %r does not support a size property." % getattr(data, "type", "?"))
        if getattr(data, "type", None) == "SUN" and size > math.pi:
            raise ValueError("size for SUN lights is an angular diameter in radians and must be at most pi.")
    spot_size = optional_number(params, "spot_size", default=None, minimum=1e-4, maximum=math.pi)
    if spot_size is not None and getattr(data, "type", None) != "SPOT":
        raise ValueError("spot_size can only be configured for SPOT lights.")
    spot_blend = optional_number(params, "spot_blend", default=None, minimum=0.0, maximum=1.0)
    if spot_blend is not None and getattr(data, "type", None) != "SPOT":
        raise ValueError("spot_blend can only be configured for SPOT lights.")
    location = optional_vector(params, "location", default=None)
    rotation_euler = optional_vector(params, "rotation_euler", default=None)
    changed = []
    if energy is not None:
        data.energy = energy
        changed.append("energy")
    if new_color is not None:
        data.color = new_color[:3]
        changed.append("color")
    if size is not None:
        _set_light_size(data, size)
        changed.append("size")
    if spot_size is not None:
        data.spot_size = spot_size
        changed.append("spot_size")
    if spot_blend is not None:
        data.spot_blend = spot_blend
        changed.append("spot_blend")
    if location is not None:
        obj.location = location
        changed.append("location")
    if rotation_euler is not None:
        obj.rotation_euler = rotation_euler
        changed.append("rotation_euler")
    if not changed:
        raise ValueError("Provide at least one light property to configure.")
    return {"changed": changed, "light": _light_summary(obj)}


def list_cameras(params):
    scene = active_scene()
    cameras = [_camera_summary(obj) for obj in scene.objects if obj.type == "CAMERA"]
    return {"cameras": cameras, "active_camera": scene.camera.name if scene.camera else None}


def create_camera(params):
    scene = active_scene()
    name = text(params.get("name", "Camera"), "name", 1, 128)
    if bpy.data.objects.get(name) is not None:
        raise ValueError("An object named %r already exists." % name)
    location = vector(params.get("location", [0, -10, 0]), "location")
    rotation_euler = vector(params.get("rotation_euler", [math.radians(90.0), 0, 0]), "rotation_euler")
    camera_type = text(params.get("camera_type", "PERSP"), "camera_type", 1, 16).upper()
    if camera_type not in {"PERSP", "ORTHO", "PANO"}:
        raise ValueError("camera_type must be PERSP, ORTHO, or PANO.")
    lens = optional_number(params, "lens", default=50.0, minimum=1.0, maximum=10000.0)
    sensor_width = optional_number(params, "sensor_width", default=36.0, minimum=1.0, maximum=10000.0)
    ortho_scale = optional_number(params, "ortho_scale", default=6.0, minimum=0.001, maximum=100000.0)
    clip_start = optional_number(params, "clip_start", default=0.1, minimum=0.0001, maximum=100000.0)
    clip_end = optional_number(params, "clip_end", default=1000.0, minimum=0.001, maximum=1e9)
    if clip_end <= clip_start:
        raise ValueError("clip_end must be greater than clip_start.")
    has_target = params.get("target_object") is not None or params.get("target_point") is not None
    target = _target_point(params, camera=None) if has_target else None
    final_rotation = _aim_rotation(location, target) if target is not None else rotation_euler
    set_active = optional_boolean(params, "set_active", default=scene.camera is None)
    data = bpy.data.cameras.new(name)
    data.lens = lens
    data.sensor_width = sensor_width
    data.type = camera_type
    if camera_type == "ORTHO":
        data.ortho_scale = ortho_scale
    data.clip_start = clip_start
    data.clip_end = clip_end
    obj = bpy.data.objects.new(name=name, data=data)
    scene.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = final_rotation
    if set_active:
        scene.camera = obj
    return _camera_summary(obj)


def configure_camera(params):
    obj = _camera_object(params.get("name"))
    data = obj.data
    lens = optional_number(params, "lens", default=None, minimum=1.0, maximum=10000.0)
    sensor_width = optional_number(params, "sensor_width", default=None, minimum=1.0, maximum=10000.0)
    camera_type = optional_text(params, "camera_type", default=None, maximum=16)
    if camera_type is not None:
        camera_type = camera_type.upper()
        if camera_type not in {"PERSP", "ORTHO", "PANO"}:
            raise ValueError("camera_type must be PERSP, ORTHO, or PANO.")
    ortho_scale = optional_number(params, "ortho_scale", default=None, minimum=0.001, maximum=100000.0)
    clip_start = optional_number(params, "clip_start", default=None, minimum=0.0001, maximum=100000.0)
    clip_end = optional_number(params, "clip_end", default=None, minimum=0.001, maximum=1e9)
    new_clip_start = clip_start if clip_start is not None else data.clip_start
    new_clip_end = clip_end if clip_end is not None else data.clip_end
    if new_clip_end <= new_clip_start:
        raise ValueError("clip_end must be greater than clip_start.")
    location = optional_vector(params, "location", default=None)
    rotation_euler = optional_vector(params, "rotation_euler", default=None)
    has_target = params.get("target_object") is not None or params.get("target_point") is not None
    target = _target_point(params, camera=None) if has_target else None
    final_location = location if location is not None else list(obj.location)
    final_rotation = _aim_rotation(final_location, target) if target is not None else rotation_euler
    changed = []
    if lens is not None:
        data.lens = lens
        changed.append("lens")
    if sensor_width is not None:
        data.sensor_width = sensor_width
        changed.append("sensor_width")
    if camera_type is not None:
        data.type = camera_type
        changed.append("camera_type")
    if ortho_scale is not None:
        data.ortho_scale = ortho_scale
        changed.append("ortho_scale")
    if clip_start is not None:
        data.clip_start = clip_start
        changed.append("clip_start")
    if clip_end is not None:
        data.clip_end = clip_end
        changed.append("clip_end")
    if location is not None:
        obj.location = location
        changed.append("location")
    if final_rotation is not None:
        obj.rotation_euler = final_rotation
        if target is not None:
            changed.append("aim")
        else:
            changed.append("rotation_euler")
    if not changed:
        raise ValueError("Provide at least one camera property to configure.")
    return {"changed": changed, "camera": _camera_summary(obj)}


def aim_camera(params):
    obj = _camera_object(params.get("name"))
    target = _target_point(params, camera=obj)
    obj.rotation_euler = _aim_rotation(obj.location, target)
    return {"camera": obj.name, "rotation_euler": rounded(obj.rotation_euler)}


def set_active_camera(params):
    scene = active_scene()
    obj = _camera_object(params.get("name"))
    scene.camera = obj
    return {"active_camera": scene.camera.name}


def get_world_settings(params):
    scene = active_scene()
    world = scene.world
    if world is None:
        return {"world": None}
    info = {
        "world": world.name,
        "use_nodes": bool(getattr(world, "use_nodes", False)),
        "color": rounded(getattr(world, "color", [0, 0, 0])),
    }
    if getattr(world, "use_nodes", False) and getattr(world, "node_tree", None) is not None:
        background = None
        for node in world.node_tree.nodes:
            if getattr(node, "type", None) == "BACKGROUND":
                background = node
                break
        if background is not None:
            color_socket = find_node_input(background, ("Color",))
            strength_socket = find_node_input(background, ("Strength",))
            if color_socket is not None and hasattr(color_socket, "default_value"):
                info["background_color"] = rounded(color_socket.default_value)
            if strength_socket is not None and hasattr(strength_socket, "default_value"):
                info["background_strength"] = round(float(strength_socket.default_value), 6)
    return info


def set_world_background(params):
    scene = active_scene()
    world_name = optional_text(params, "world_name", default=None, maximum=128)
    rgb = color(optional_color(params, "color", default=[0.05, 0.05, 0.05]), "color")[:3]
    strength = optional_number(params, "strength", default=1.0, minimum=0.0, maximum=1e9)
    world = scene.world
    created_world = False
    if world_name is not None:
        world = bpy.data.worlds.get(world_name)
        if world is None:
            world = bpy.data.worlds.new(world_name)
            created_world = True
    elif world is None:
        world = bpy.data.worlds.new("MCP World")
        created_world = True
    try:
        world.use_nodes = True
        tree = getattr(world, "node_tree", None)
        if tree is None:
            raise RuntimeError("World %r has no node tree." % world.name)
        background = None
        for node in tree.nodes:
            if getattr(node, "type", None) == "BACKGROUND":
                background = node
                break
        if background is None:
            background = tree.nodes.new(type="ShaderNodeBackground")
            output = None
            for node in tree.nodes:
                if getattr(node, "type", None) == "OUTPUT_WORLD":
                    output = node
                    break
            if output is None:
                output = tree.nodes.new(type="ShaderNodeOutputWorld")
            tree.links.new(background.outputs["Background"], output.inputs["Surface"])
        color_socket = find_node_input(background, ("Color",))
        strength_socket = find_node_input(background, ("Strength",))
        if color_socket is None or strength_socket is None:
            raise RuntimeError("Background node is missing Color or Strength inputs.")
        color_socket.default_value = (rgb[0], rgb[1], rgb[2], 1.0)
        strength_socket.default_value = strength
    except Exception:
        if created_world:
            bpy.data.worlds.remove(world)
        raise
    world.color = rgb
    scene.world = world
    return get_world_settings(params)
