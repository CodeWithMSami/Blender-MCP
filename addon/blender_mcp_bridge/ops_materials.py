"""Material creation, properties, node graph editing, and assignment operations."""

import math

import bpy

from .compat import find_node_input, set_node_input
from .ops_common import get_object
from .validation import (
    color,
    integer,
    json_safe,
    optional_color,
    optional_number,
    optional_text,
    text,
    vector,
)


PRINCIPLED_INPUTS = {
    "base_color": ("Base Color",),
    "metallic": ("Metallic",),
    "roughness": ("Roughness",),
    "alpha": ("Alpha",),
    "specular": ("Specular IOR Level", "Specular"),
    "ior": ("IOR",),
    "emission_color": ("Emission Color", "Emission"),
    "emission_strength": ("Emission Strength",),
    "transmission": ("Transmission Weight", "Transmission"),
}


def _material(name):
    name = text(name, "material_name", 1, 128)
    mat = bpy.data.materials.get(name)
    if mat is None:
        raise ValueError("No material named %r exists." % name)
    return mat


def _node_tree(mat):
    mat.use_nodes = True
    tree = getattr(mat, "node_tree", None)
    if tree is None:
        raise RuntimeError("Material %r has no node tree." % mat.name)
    return tree


def _principled_node(mat):
    tree = _node_tree(mat)
    for node in tree.nodes:
        if getattr(node, "type", None) == "BSDF_PRINCIPLED":
            return node
    for preferred in ("Principled BSDF", "Principled"):
        node = tree.nodes.get(preferred)
        if node is not None:
            return node
    return None


def _node_summary(node):
    inputs = []
    for socket in list(node.inputs)[:100]:
        entry = {"name": socket.name, "type": getattr(socket, "type", None)}
        if hasattr(socket, "default_value"):
            try:
                entry["value"] = json_safe(socket.default_value)
            except (AttributeError, TypeError, ValueError):
                pass
        inputs.append(entry)
    outputs = [{"name": socket.name, "type": getattr(socket, "type", None)} for socket in list(node.outputs)[:100]]
    return {
        "name": node.name,
        "type": getattr(node, "type", None),
        "bl_idname": getattr(node, "bl_idname", None),
        "label": getattr(node, "label", ""),
        "location": [round(float(value), 3) for value in getattr(node, "location", [0, 0])],
        "inputs": inputs,
        "outputs": outputs,
    }


def _material_summary(mat):
    principled = _principled_node(mat) if getattr(mat, "use_nodes", False) else None
    summary = {
        "name": mat.name,
        "use_nodes": bool(getattr(mat, "use_nodes", False)),
        "users": getattr(mat, "users", 0),
        "diffuse_color": [round(float(value), 6) for value in getattr(mat, "diffuse_color", [0, 0, 0, 1])],
    }
    if principled is not None:
        for key, aliases in PRINCIPLED_INPUTS.items():
            socket = find_node_input(principled, aliases)
            if socket is not None and hasattr(socket, "default_value"):
                summary[key] = json_safe(socket.default_value)
    if getattr(mat, "use_nodes", False) and getattr(mat, "node_tree", None) is not None:
        summary["node_count"] = len(mat.node_tree.nodes)
        summary["link_count"] = len(mat.node_tree.links)
    return json_safe(summary)


def _validate_material_properties(params):
    properties = {}
    base_color = optional_color(params, "base_color", default=None)
    if base_color is not None:
        properties["base_color"] = base_color
    for key in ("metallic", "roughness", "alpha", "specular", "ior", "emission_strength", "transmission"):
        minimum, maximum = (0.0, 1.0)
        if key == "ior":
            minimum, maximum = 1.0, 3.0
        elif key == "emission_strength":
            minimum, maximum = 0.0, 100000.0
        value = optional_number(params, key, default=None, minimum=minimum, maximum=maximum)
        if value is not None:
            properties[key] = value
    emission_color = optional_color(params, "emission_color", default=None)
    if emission_color is not None:
        properties["emission_color"] = emission_color
    if not properties:
        raise ValueError(
            "Provide at least one material property: base_color, metallic, roughness, alpha, "
            "specular, ior, emission_color, emission_strength, or transmission."
        )
    return properties


def _apply_material_properties(mat, properties):
    _node_tree(mat)
    principled = _principled_node(mat)
    if principled is None:
        raise RuntimeError("Material %r has no Principled BSDF node." % mat.name)
    sockets = {}
    for key in properties:
        aliases = PRINCIPLED_INPUTS[key]
        socket = find_node_input(principled, aliases)
        if socket is None:
            raise ValueError(
                "Material %r does not expose a compatible %s input (%s)."
                % (mat.name, key, ", ".join(aliases))
            )
        if not hasattr(socket, "default_value"):
            raise ValueError("Input %r on material %r is not configurable." % (socket.name, mat.name))
        sockets[key] = socket
    changed = []
    for key, value in properties.items():
        if key == "base_color":
            mat.diffuse_color = value
        try:
            sockets[key].default_value = value
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "Invalid value for material property %r on %r: %s" % (key, mat.name, exc)
            ) from exc
        changed.append(key)
    return changed


def list_materials(params):
    materials = [_material_summary(mat) for mat in list(bpy.data.materials)[:200]]
    return {"materials": materials, "count": len(bpy.data.materials)}


def create_material(params):
    name = text(params.get("name"), "name", 1, 128)
    if bpy.data.materials.get(name) is not None:
        raise ValueError("A material named %r already exists." % name)
    base_color = color(params.get("base_color", [0.8, 0.8, 0.8, 1.0]), "base_color")
    metallic = optional_number(params, "metallic", default=0.0, minimum=0.0, maximum=1.0)
    roughness = optional_number(params, "roughness", default=0.5, minimum=0.0, maximum=1.0)
    alpha = optional_number(params, "alpha", default=1.0, minimum=0.0, maximum=1.0)
    mat = bpy.data.materials.new(name=name)
    try:
        mat.use_nodes = True
        mat.diffuse_color = base_color
        principled = _principled_node(mat)
        if principled is None:
            raise RuntimeError("Blender did not create a Principled BSDF node for the material.")
        set_node_input(principled, PRINCIPLED_INPUTS["base_color"], base_color)
        set_node_input(principled, PRINCIPLED_INPUTS["metallic"], metallic)
        set_node_input(principled, PRINCIPLED_INPUTS["roughness"], roughness)
        set_node_input(principled, PRINCIPLED_INPUTS["alpha"], alpha)
    except Exception:
        bpy.data.materials.remove(mat, do_unlink=True)
        raise
    return _material_summary(mat)


def update_material(params):
    mat = _material(params.get("material_name", params.get("name")))
    properties = _validate_material_properties(params)
    changed = _apply_material_properties(mat, properties)
    return {"material": _material_summary(mat), "changed": changed}


def delete_material(params):
    mat = _material(params.get("material_name", params.get("name")))
    name = mat.name
    bpy.data.materials.remove(mat, do_unlink=True)
    return {"removed": name}


def assign_material(params):
    obj = get_object(params.get("object_name"))
    mat = _material(params.get("material_name"))
    if getattr(obj, "data", None) is None or not hasattr(obj.data, "materials"):
        raise ValueError("Object %r does not support material assignment." % obj.name)
    raw_faces = params.get("face_indices")
    face_indices = None
    if raw_faces is not None:
        if obj.type != "MESH":
            raise ValueError("face_indices can only be used with mesh objects.")
        if not isinstance(raw_faces, list) or not raw_faces or len(raw_faces) > 10000:
            raise ValueError("face_indices must be a non-empty list of at most 10000 face indices.")
        polygons = obj.data.polygons
        if len(polygons) == 0:
            raise ValueError("Object %r has no faces to assign a material to." % obj.name)
        face_indices = [
            integer(raw_index, "face_indices index", 0, len(polygons) - 1)
            for raw_index in raw_faces
        ]
    slot_index = None
    for index, slot_material in enumerate(obj.data.materials):
        if slot_material == mat:
            slot_index = index
            break
    if slot_index is None:
        obj.data.materials.append(mat)
        slot_index = len(obj.data.materials) - 1
    assigned_faces = 0
    if face_indices is not None:
        polygons = obj.data.polygons
        for index in face_indices:
            polygons[index].material_index = slot_index
            assigned_faces += 1
        obj.data.update()
    else:
        try:
            obj.active_material = mat
        except (AttributeError, TypeError):
            pass
    return {
        "object": obj.name,
        "material": mat.name,
        "slot_index": slot_index,
        "assigned_faces": assigned_faces if face_indices is not None else None,
    }


def list_material_nodes(params):
    mat = _material(params.get("material_name"))
    tree = _node_tree(mat)
    nodes = [_node_summary(node) for node in list(tree.nodes)[:200]]
    links = []
    for link in list(tree.links)[:500]:
        links.append({
            "from_node": link.from_node.name,
            "from_socket": link.from_socket.name,
            "to_node": link.to_node.name,
            "to_socket": link.to_socket.name,
        })
    return json_safe({"material": mat.name, "nodes": nodes, "links": links})


def add_material_node(params):
    mat = _material(params.get("material_name"))
    tree = _node_tree(mat)
    node_type = text(params.get("node_type"), "node_type", 1, 128)
    name = optional_text(params, "name", default=None, maximum=128)
    if name is not None and tree.nodes.get(name) is not None:
        raise ValueError("A node named %r already exists in material %r." % (name, mat.name))
    location = vector(params.get("location", [0, 0]), "location", dimensions=2, minimum=-100000.0, maximum=100000.0)
    try:
        node = tree.nodes.new(type=node_type)
    except (RuntimeError, TypeError, ValueError) as exc:
        raise ValueError("Could not create node of type %r: %s" % (node_type, exc)) from exc
    if name is not None:
        node.name = name
    node.location = location
    return {"material": mat.name, "node": _node_summary(node)}


def _input_socket(node, input_name):
    socket = node.inputs.get(input_name)
    if socket is None:
        aliases = None
        if getattr(node, "type", None) == "BSDF_PRINCIPLED":
            aliases = {
                "Specular": ("Specular IOR Level", "Specular"),
                "Specular IOR Level": ("Specular IOR Level", "Specular"),
                "Emission": ("Emission Color", "Emission"),
                "Emission Color": ("Emission Color", "Emission"),
                "Transmission": ("Transmission Weight", "Transmission"),
                "Transmission Weight": ("Transmission Weight", "Transmission"),
            }.get(input_name)
        if aliases:
            for alias in aliases:
                socket = node.inputs.get(alias)
                if socket is not None:
                    break
    if socket is None:
        raise ValueError("Node %r has no input named %r." % (node.name, input_name))
    return socket


def _validate_node_value(value, depth=0):
    if value is None or isinstance(value, bool) or isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Node input values must be finite.")
        return value
    if isinstance(value, str):
        if len(value) > 1024 or "\x00" in value:
            raise ValueError("Node input strings must be at most 1024 characters without null bytes.")
        return value
    if isinstance(value, (list, tuple)):
        if depth >= 3 or len(value) > 16:
            raise ValueError("Node input vector values are limited to depth 3 and 16 items.")
        return [_validate_node_value(item, depth + 1) for item in value]
    raise ValueError("Node input value must be a JSON scalar, string, or bounded list.")


def set_material_node_input(params):
    mat = _material(params.get("material_name"))
    node_name = text(params.get("node_name"), "node_name", 1, 128)
    input_name = text(params.get("input_name"), "input_name", 1, 128)
    value = _validate_node_value(params.get("value"))
    tree = _node_tree(mat)
    node = tree.nodes.get(node_name)
    if node is None:
        raise ValueError("Node %r does not exist in material %r." % (node_name, mat.name))
    socket = _input_socket(node, input_name)
    if not hasattr(socket, "default_value"):
        raise ValueError("Input %r on node %r is not configurable." % (input_name, node.name))
    try:
        socket.default_value = value
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "Invalid value for input %r on node %r: %s" % (input_name, node.name, exc)
        ) from exc
    return json_safe({
        "material": mat.name,
        "node": node.name,
        "input": socket.name,
        "value": json_safe(socket.default_value),
    })


def connect_material_nodes(params):
    mat = _material(params.get("material_name"))
    tree = _node_tree(mat)
    from_name = text(params.get("from_node"), "from_node", 1, 128)
    to_name = text(params.get("to_node"), "to_node", 1, 128)
    from_node = tree.nodes.get(from_name)
    to_node = tree.nodes.get(to_name)
    if from_node is None:
        raise ValueError("Node %r does not exist in material %r." % (from_name, mat.name))
    if to_node is None:
        raise ValueError("Node %r does not exist in material %r." % (to_name, mat.name))
    from_socket_name = text(params.get("from_output", "output"), "from_output", 1, 128)
    to_socket_name = text(params.get("to_input", "input"), "to_input", 1, 128)
    from_socket = from_node.outputs.get(from_socket_name)
    if from_socket is None:
        available = ", ".join(socket.name for socket in from_node.outputs)
        raise ValueError("Node %r has no output %r. Available: %s" % (from_name, from_socket_name, available))
    to_socket = _input_socket(to_node, to_socket_name)
    link = tree.links.new(from_socket, to_socket)
    return {
        "material": mat.name,
        "from_node": link.from_node.name,
        "from_socket": link.from_socket.name,
        "to_node": link.to_node.name,
        "to_socket": link.to_socket.name,
    }


def remove_material_node(params):
    mat = _material(params.get("material_name"))
    tree = _node_tree(mat)
    node_name = text(params.get("node_name"), "node_name", 1, 128)
    node = tree.nodes.get(node_name)
    if node is None:
        raise ValueError("Node %r does not exist in material %r." % (node_name, mat.name))
    tree.nodes.remove(node)
    return {"material": mat.name, "removed": node_name}
