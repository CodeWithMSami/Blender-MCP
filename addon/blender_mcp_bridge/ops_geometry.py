"""Primitive creation, mesh inspection, editing, and mode operations."""

import bmesh
import bpy

from . import primitives
from .compat import ensure_object_mode, object_context
from .ops_common import active_scene, get_object, object_summary, require_mesh_object, rounded
from .validation import (
    integer,
    json_safe,
    number,
    optional_boolean,
    optional_mapping,
    text,
    vector,
    vector_list,
)


PARAMETER_KEYS = {
    "plane": ("size_x", "size_y"),
    "cube": ("size",),
    "uv_sphere": ("radius", "segments", "rings"),
    "ico_sphere": ("radius", "subdivisions"),
    "cylinder": ("radius", "depth", "vertices"),
    "cone": ("radius1", "radius2", "depth", "vertices"),
    "torus": ("major_radius", "minor_radius", "major_segments", "minor_segments"),
}
MAX_NEW_VERTICES = 10000
MAX_NEW_FACES = 10000
MAX_FACE_VERTICES = 64


def _mesh_stats(obj):
    mesh = obj.data
    return {
        "object": obj.name,
        "vertices": len(mesh.vertices),
        "edges": len(mesh.edges),
        "polygons": len(mesh.polygons),
        "materials": [material.name if material else None for material in mesh.materials],
        "modifiers": [{"name": modifier.name, "type": modifier.type} for modifier in obj.modifiers],
    }


def create_primitive(params):
    primitive_type = text(params.get("primitive_type"), "primitive_type", 1, 32).lower()
    if primitive_type not in primitives.GENERATORS:
        raise ValueError(
            "primitive_type must be one of: " + ", ".join(sorted(primitives.GENERATORS))
        )
    parameters = optional_mapping(params, "parameters")
    allowed_keys = PARAMETER_KEYS[primitive_type]
    unknown = sorted(set(parameters) - set(allowed_keys))
    if unknown:
        raise ValueError(
            "Unsupported parameters for %s: %s" % (primitive_type, ", ".join(unknown))
        )
    name = params.get("name")
    if name is None:
        name = "MCP " + primitive_type.replace("_", " ").title()
    name = text(name, "name", 1, 128)
    location = vector(params.get("location", [0, 0, 0]), "location")
    rotation_euler = vector(params.get("rotation_euler", [0, 0, 0]), "rotation_euler")
    scale = vector(params.get("scale", [1, 1, 1]), "scale", minimum=0.0001, maximum=1000.0)

    generator = primitives.GENERATORS[primitive_type]
    vertices, faces = generator(**parameters)
    scene = active_scene()
    mesh = bpy.data.meshes.new(name + " Mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.validate(verbose=False)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = rotation_euler
    obj.scale = scale
    return json_safe({
        "object": object_summary(obj),
        "mesh": _mesh_stats(obj),
    })


def get_mesh_info(params):
    obj = require_mesh_object(params.get("name"))
    include_geometry = optional_boolean(params, "include_geometry", default=False)
    result = {"object": object_summary(obj), "mesh": _mesh_stats(obj)}
    if include_geometry:
        vertices = [rounded(vertex.co) for vertex in list(obj.data.vertices)[:2000]]
        edges = [list(edge.vertices) for edge in list(obj.data.edges)[:2000]]
        polygons = [list(polygon.vertices) for polygon in list(obj.data.polygons)[:2000]]
        result["geometry"] = {
            "vertices": vertices,
            "edges": edges,
            "polygons": polygons,
            "truncated": (
                len(obj.data.vertices) > 2000
                or len(obj.data.edges) > 2000
                or len(obj.data.polygons) > 2000
            ),
        }
    return json_safe(result)


def set_mesh_vertex(params):
    obj = require_mesh_object(params.get("name"))
    mesh = obj.data
    if len(mesh.vertices) == 0:
        raise ValueError("Object %r has no vertices to edit." % obj.name)
    index = integer(params.get("vertex_index"), "vertex_index", 0, len(mesh.vertices) - 1)
    location = vector(params.get("location"), "location")
    mesh.vertices[index].co = location
    mesh.update()
    return {"object": obj.name, "vertex_index": index, "location": rounded(mesh.vertices[index].co)}


def add_mesh_geometry(params):
    obj = require_mesh_object(params.get("name"))
    vertices = vector_list(params.get("vertices"), "vertices")
    raw_faces = params.get("faces")
    if not vertices:
        raise ValueError("vertices must contain at least one vertex.")
    if not isinstance(raw_faces, (list, tuple)) or not raw_faces:
        raise ValueError("faces must contain at least one face.")
    if len(raw_faces) > MAX_NEW_FACES:
        raise ValueError("faces exceeds the %d-item limit." % MAX_NEW_FACES)
    faces = []
    for face_index, face in enumerate(raw_faces):
        if not isinstance(face, (list, tuple)) or not 3 <= len(face) <= MAX_FACE_VERTICES:
            raise ValueError(
                "faces[%d] must contain between 3 and %d vertex indices." % (face_index, MAX_FACE_VERTICES)
            )
        validated = []
        for raw_index in face:
            index = integer(raw_index, "faces[%d] index" % face_index, 0, len(vertices) - 1)
            if index in validated:
                raise ValueError("faces[%d] contains a duplicate vertex index." % face_index)
            validated.append(index)
        faces.append(validated)

    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        new_verts = [bm.verts.new(vertex) for vertex in vertices]
        bm.verts.ensure_lookup_table()
        for face in faces:
            try:
                bm.faces.new([new_verts[index] for index in face])
            except ValueError as exc:
                raise ValueError("Could not add face %r: %s" % (face, exc)) from exc
        bm.normal_update()
        bm.to_mesh(obj.data)
    finally:
        bm.free()
    obj.data.update()
    return {"object": obj.name, "mesh": _mesh_stats(obj)}


def add_mesh_edges(params):
    obj = require_mesh_object(params.get("name"))
    mesh = obj.data
    raw_edges = params.get("edges")
    if not isinstance(raw_edges, list) or not raw_edges:
        raise ValueError("edges must be a non-empty list of vertex index pairs.")
    if len(raw_edges) > MAX_NEW_FACES:
        raise ValueError("edges exceeds the %d-item limit." % MAX_NEW_FACES)
    if len(mesh.vertices) < 2:
        raise ValueError("Object %r needs at least two vertices to add an edge." % obj.name)
    existing = set()
    for edge in mesh.edges:
        existing.add(tuple(sorted(int(value) for value in edge.vertices)))
    pairs = []
    requested = set()
    for edge_index, raw_edge in enumerate(raw_edges):
        if not isinstance(raw_edge, (list, tuple)) or len(raw_edge) != 2:
            raise ValueError("edges[%d] must contain exactly two vertex indices." % edge_index)
        first = integer(raw_edge[0], "edges[%d][0]" % edge_index, 0, len(mesh.vertices) - 1)
        second = integer(raw_edge[1], "edges[%d][1]" % edge_index, 0, len(mesh.vertices) - 1)
        if first == second:
            raise ValueError("edges[%d] must connect two different vertices." % edge_index)
        pair = tuple(sorted((first, second)))
        if pair in existing:
            raise ValueError("An edge between vertices %d and %d already exists." % pair)
        if pair in requested:
            raise ValueError("edges contains a duplicate edge between vertices %d and %d." % pair)
        requested.add(pair)
        pairs.append(pair)

    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bm.verts.ensure_lookup_table()
        for first, second in pairs:
            bm.edges.new((bm.verts[first], bm.verts[second]))
        bm.normal_update()
        bm.to_mesh(mesh)
    finally:
        bm.free()
    mesh.update()
    return {"object": obj.name, "added_edges": len(pairs), "mesh": _mesh_stats(obj)}


def delete_mesh_edges(params):
    obj = require_mesh_object(params.get("name"))
    raw_indices = params.get("edge_indices")
    if not isinstance(raw_indices, list) or not raw_indices:
        raise ValueError("edge_indices must be a non-empty list of integers.")
    if len(raw_indices) > MAX_NEW_FACES:
        raise ValueError("edge_indices exceeds the %d-item limit." % MAX_NEW_FACES)
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        bm.edges.ensure_lookup_table()
        if len(bm.edges) == 0:
            raise ValueError("Object %r has no edges to delete." % obj.name)
        indices = []
        for raw_index in raw_indices:
            index = integer(raw_index, "edge_indices index", 0, len(bm.edges) - 1)
            if index not in indices:
                indices.append(index)
        edges = [bm.edges[index] for index in indices]
        bmesh.ops.delete(bm, geom=edges, context="EDGES")
        bm.to_mesh(obj.data)
    finally:
        bm.free()
    obj.data.update()
    return {"object": obj.name, "removed_edges": len(indices), "mesh": _mesh_stats(obj)}


def delete_mesh_faces(params):
    obj = require_mesh_object(params.get("name"))
    raw_indices = params.get("face_indices")
    if not isinstance(raw_indices, list) or not raw_indices:
        raise ValueError("face_indices must be a non-empty list of integers.")
    if len(raw_indices) > MAX_NEW_FACES:
        raise ValueError("face_indices exceeds the %d-item limit." % MAX_NEW_FACES)
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        if len(bm.faces) == 0:
            raise ValueError("Object %r has no faces to delete." % obj.name)
        indices = []
        for raw_index in raw_indices:
            index = integer(raw_index, "face_indices index", 0, len(bm.faces) - 1)
            if index not in indices:
                indices.append(index)
        faces = [bm.faces[index] for index in indices]
        bmesh.ops.delete(bm, geom=faces, context="FACES")
        bm.to_mesh(obj.data)
    finally:
        bm.free()
    obj.data.update()
    return {"object": obj.name, "removed_faces": len(indices), "mesh": _mesh_stats(obj)}


def delete_mesh_vertices(params):
    obj = require_mesh_object(params.get("name"))
    raw_indices = params.get("vertex_indices")
    if not isinstance(raw_indices, list) or not raw_indices:
        raise ValueError("vertex_indices must be a non-empty list of integers.")
    if len(raw_indices) > MAX_NEW_VERTICES:
        raise ValueError("vertex_indices exceeds the %d-item limit." % MAX_NEW_VERTICES)
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        bm.verts.ensure_lookup_table()
        if len(bm.verts) == 0:
            raise ValueError("Object %r has no vertices to delete." % obj.name)
        indices = []
        for raw_index in raw_indices:
            index = integer(raw_index, "vertex_indices index", 0, len(bm.verts) - 1)
            if index not in indices:
                indices.append(index)
        vertices = [bm.verts[index] for index in indices]
        bmesh.ops.delete(bm, geom=vertices, context="VERTS")
        bm.to_mesh(obj.data)
    finally:
        bm.free()
    obj.data.update()
    return {"object": obj.name, "removed_vertices": len(indices), "mesh": _mesh_stats(obj)}


def mesh_operation(params):
    obj = require_mesh_object(params.get("name"))
    operation = text(params.get("operation"), "operation", 1, 64).lower()
    parameters = optional_mapping(params, "parameters")
    allowed_parameters = {
        "subdivide": {"cuts"},
        "triangulate": set(),
        "recalculate_normals": set(),
        "remove_doubles": {"distance"},
        "bevel": {"offset", "segments", "profile"},
        "extrude_faces": {"face_indices", "translation"},
    }
    if operation not in allowed_parameters:
        raise ValueError(
            "operation must be one of: subdivide, triangulate, recalculate_normals, "
            "remove_doubles, bevel, extrude_faces."
        )
    unknown = sorted(set(parameters) - allowed_parameters[operation])
    if unknown:
        raise ValueError(
            "Unsupported parameters for %s: %s" % (operation, ", ".join(unknown))
        )
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        if operation == "subdivide":
            cuts = integer(parameters.get("cuts", 1), "cuts", 1, 10)
            bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=cuts, use_grid_fill=True)
        elif operation == "triangulate":
            bmesh.ops.triangulate(bm, faces=bm.faces[:])
        elif operation == "recalculate_normals":
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        elif operation == "remove_doubles":
            distance = number(parameters.get("distance", 0.001), "distance", 0.000001, 1000.0)
            bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=distance)
        elif operation == "bevel":
            offset = number(parameters.get("offset", 0.1), "offset", 0.000001, 1000.0)
            segments = integer(parameters.get("segments", 1), "segments", 1, 16)
            profile = number(parameters.get("profile", 0.5), "profile", -1.0, 1.0)
            geometry = list(bm.edges)
            if not geometry:
                raise ValueError("No edges are available to bevel.")
            try:
                bmesh.ops.bevel(
                    bm, geom=geometry, offset=offset, segments=segments, profile=profile, affect="EDGES"
                )
            except TypeError:
                bmesh.ops.bevel(bm, geom=geometry, offset=offset, segments=segments, profile=profile)
        elif operation == "extrude_faces":
            raw_indices = parameters.get("face_indices")
            if raw_indices is None:
                bm.faces.ensure_lookup_table()
                faces = list(bm.faces)
            else:
                if not isinstance(raw_indices, list) or not raw_indices or len(raw_indices) > MAX_NEW_FACES:
                    raise ValueError(
                        "face_indices must be a non-empty list of at most %d integers." % MAX_NEW_FACES
                    )
                bm.faces.ensure_lookup_table()
                if len(bm.faces) == 0:
                    raise ValueError("No faces are available to extrude.")
                faces = []
                for raw_index in raw_indices:
                    index = integer(raw_index, "face_indices index", 0, len(bm.faces) - 1)
                    if bm.faces[index] not in faces:
                        faces.append(bm.faces[index])
            if not faces:
                raise ValueError("No faces are available to extrude.")
            translation = vector(parameters.get("translation", [0, 0, 0]), "translation")
            result = bmesh.ops.extrude_face_region(bm, geom=faces)
            vertices = [element for element in result["geom"] if isinstance(element, bmesh.types.BMVert)]
            bmesh.ops.translate(bm, verts=vertices, vec=translation)
        bm.normal_update()
        bm.to_mesh(obj.data)
    finally:
        bm.free()
    obj.data.update()
    return {"object": obj.name, "operation": operation, "mesh": _mesh_stats(obj)}


def set_object_mode(params):
    obj = get_object(params.get("name"))
    mode = text(params.get("mode"), "mode", 4, 16).upper()
    if mode not in {"OBJECT", "EDIT"}:
        raise ValueError("mode must be OBJECT or EDIT.")
    ensure_object_mode()
    if mode == "OBJECT":
        with object_context(obj):
            result = bpy.ops.object.mode_set(mode="OBJECT")
    else:
        for item in list(bpy.context.selected_objects):
            try:
                item.select_set(False)
            except (AttributeError, RuntimeError):
                pass
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        result = bpy.ops.object.mode_set(mode="EDIT")
    if "FINISHED" not in getattr(result, "__iter__", lambda: [])():
        raise RuntimeError("Blender did not switch the object mode.")
    return {
        "object": obj.name,
        "mode": getattr(obj, "mode", mode),
        "active": getattr(getattr(bpy.context.view_layer.objects, "active", None), "name", None),
    }
