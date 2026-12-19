"""Object keyframe, animation inspection, and timeline operations."""

from .ops_common import active_scene, get_object
from .validation import (
    boolean,
    integer,
    json_safe,
    number,
    optional_int,
    optional_number,
    optional_text,
    text,
    vector,
)


ALLOWED_DATA_PATHS = {
    "location": 3,
    "rotation_euler": 3,
    "rotation_quaternion": 4,
    "rotation_axis_angle": 4,
    "scale": 3,
    "hide_viewport": None,
    "hide_render": None,
    "color": 4,
}
INTERPOLATION_MODES = {
    "CONSTANT", "LINEAR", "BEZIER", "SINE", "QUAD", "CUBIC", "QUART", "QUINT",
    "EXPO", "CIRC", "BACK", "BOUNCE", "ELASTIC",
}


def _action_fcurves(obj):
    animation = getattr(obj, "animation_data", None)
    action = getattr(animation, "action", None) if animation is not None else None
    if action is None:
        return None, []
    legacy = []
    if hasattr(action, "fcurves"):
        try:
            legacy = list(action.fcurves)
        except (AttributeError, TypeError, RuntimeError):
            legacy = []
    if legacy:
        return action, legacy
    fcurves = []
    try:
        for layer in action.layers:
            for strip in layer.strips:
                for channelbag in strip.channelbags:
                    fcurves.extend(list(channelbag.fcurves))
    except (AttributeError, TypeError):
        pass
    return action, fcurves if fcurves else legacy


def _fcurve_summary(fcurve):
    points = []
    for point in list(getattr(fcurve, "keyframe_points", []))[:500]:
        points.append({
            "frame": round(float(point.co[0]), 6),
            "value": round(float(point.co[1]), 6),
            "interpolation": getattr(point, "interpolation", None),
        })
    return {
        "data_path": fcurve.data_path,
        "array_index": fcurve.array_index,
        "keyframes": points,
    }


def _animation_summary(obj):
    action, fcurves = _action_fcurves(obj)
    if action is None:
        return {"object": obj.name, "has_animation": False}
    frame_range = getattr(action, "frame_range", None)
    return json_safe({
        "object": obj.name,
        "has_animation": True,
        "action": action.name,
        "frame_range": [round(float(value), 3) for value in frame_range] if frame_range else None,
        "fcurves": [_fcurve_summary(fcurve) for fcurve in fcurves[:200]],
        "total_fcurves": len(fcurves),
    })


def _validate_interpolation(value):
    interpolation = text(value, "interpolation", 1, 32).upper()
    if interpolation not in INTERPOLATION_MODES:
        raise ValueError("interpolation must be one of: " + ", ".join(sorted(INTERPOLATION_MODES)))
    return interpolation


def create_keyframe(params):
    obj = get_object(params.get("name"))
    data_path = text(params.get("data_path"), "data_path", 1, 64)
    if data_path not in ALLOWED_DATA_PATHS:
        raise ValueError("data_path must be one of: " + ", ".join(sorted(ALLOWED_DATA_PATHS)))
    frame = integer(params.get("frame"), "frame", -1000000, 1000000)
    index = optional_int(params, "index", default=-1, minimum=-1, maximum=3)
    value = params.get("value")
    dimensions = ALLOWED_DATA_PATHS[data_path]
    interpolation = params.get("interpolation")
    if interpolation is not None:
        interpolation = _validate_interpolation(interpolation)
    if data_path in {"hide_viewport", "hide_render"}:
        value = boolean(value, "value")
        index = -1
        setattr(obj, data_path, value)
    elif dimensions is not None:
        if index == -1:
            value = vector(value, "value", dimensions=dimensions)
            setattr(obj, data_path, value)
        else:
            if index >= dimensions:
                raise ValueError("index must be between 0 and %d for %s." % (dimensions - 1, data_path))
            value = number(value, "value")
            current = list(getattr(obj, data_path))
            current[index] = value
            setattr(obj, data_path, current)
    else:
        raise ValueError("Unsupported animation data_path.")
    obj.keyframe_insert(data_path=data_path, frame=frame, index=index)
    if interpolation is not None:
        _, fcurves = _action_fcurves(obj)
        for fcurve in fcurves:
            if fcurve.data_path == data_path and (index == -1 or fcurve.array_index == index):
                for point in fcurve.keyframe_points:
                    if abs(point.co[0] - frame) < 1e-4:
                        point.interpolation = interpolation
    return _animation_summary(obj)


def list_animation(params):
    obj = get_object(params.get("name"))
    return _animation_summary(obj)


def delete_keyframe(params):
    obj = get_object(params.get("name"))
    data_path = text(params.get("data_path"), "data_path", 1, 64)
    if data_path not in ALLOWED_DATA_PATHS:
        raise ValueError("data_path must be one of: " + ", ".join(sorted(ALLOWED_DATA_PATHS)))
    frame = integer(params.get("frame"), "frame", -1000000, 1000000)
    index = optional_int(params, "index", default=-1, minimum=-1, maximum=3)
    action, fcurves = _action_fcurves(obj)
    if action is None:
        return {"object": obj.name, "removed": 0}
    removed = 0
    for fcurve in list(fcurves):
        if fcurve.data_path != data_path:
            continue
        if index != -1 and fcurve.array_index != index:
            continue
        for point in reversed(list(fcurve.keyframe_points)):
            if abs(point.co[0] - frame) < 1e-4:
                fcurve.keyframe_points.remove(point)
                removed += 1
    return {"object": obj.name, "removed": removed, "animation": _animation_summary(obj)}


def set_animation_interpolation(params):
    obj = get_object(params.get("name"))
    interpolation = _validate_interpolation(params.get("interpolation"))
    data_path = optional_text(params, "data_path", default=None, maximum=64)
    if data_path is not None and data_path not in ALLOWED_DATA_PATHS:
        raise ValueError("data_path must be one of: " + ", ".join(sorted(ALLOWED_DATA_PATHS)))
    action, fcurves = _action_fcurves(obj)
    if action is None:
        raise ValueError("Object %r has no animation data." % obj.name)
    updated = 0
    for fcurve in fcurves:
        if data_path is not None and fcurve.data_path != data_path:
            continue
        for point in fcurve.keyframe_points:
            point.interpolation = interpolation
            updated += 1
    return {"object": obj.name, "interpolation": interpolation, "updated_keyframes": updated}


def clear_animation(params):
    obj = get_object(params.get("name"))
    had_animation = bool(getattr(obj, "animation_data", None))
    obj.animation_data_clear()
    return {"object": obj.name, "cleared": had_animation}


def get_scene_timeline(params):
    scene = active_scene()
    render = scene.render
    fps = getattr(render, "fps", None)
    fps_base = getattr(render, "fps_base", None)
    effective_fps = None
    if isinstance(fps, (int, float)) and isinstance(fps_base, (int, float)) and fps_base > 0:
        effective_fps = round(float(fps) / float(fps_base), 6)
    return {
        "scene": scene.name,
        "frame_start": scene.frame_start,
        "frame_end": scene.frame_end,
        "frame_current": scene.frame_current,
        "fps": fps,
        "fps_base": fps_base,
        "effective_fps": effective_fps,
    }


def set_scene_timeline(params):
    scene = active_scene()
    render = scene.render
    frame_start = optional_int(params, "frame_start", default=None, minimum=-1000000, maximum=1000000)
    frame_end = optional_int(params, "frame_end", default=None, minimum=-1000000, maximum=1000000)
    frame_current = optional_int(params, "frame_current", default=None, minimum=-1000000, maximum=1000000)
    fps = optional_number(params, "fps", default=None, minimum=1.0, maximum=240.0)
    new_start = frame_start if frame_start is not None else scene.frame_start
    new_end = frame_end if frame_end is not None else scene.frame_end
    if new_start > new_end:
        raise ValueError("frame_start must not exceed frame_end.")
    changed = []
    if frame_start is not None:
        scene.frame_start = frame_start
        changed.append("frame_start")
    if frame_end is not None:
        scene.frame_end = frame_end
        changed.append("frame_end")
    if frame_current is not None:
        scene.frame_current = frame_current
        changed.append("frame_current")
    if fps is not None:
        rounded_fps = int(round(fps))
        if rounded_fps < 1:
            rounded_fps = 1
        render.fps = rounded_fps
        render.fps_base = 1.0 if abs(fps - rounded_fps) < 1e-6 else round(rounded_fps / fps, 6)
        changed.append("fps")
    if not changed:
        raise ValueError("Provide at least one of frame_start, frame_end, frame_current, or fps.")
    result = get_scene_timeline(params)
    result["changed"] = changed
    return result
