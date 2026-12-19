"""Small fake Blender runtime used by unit tests.

This is intentionally limited to the bpy, bmesh, and mathutils surface used by
the add-on. It verifies Python-side logic and protocol behavior; it is not a
substitute for real Blender integration tests.
"""

from __future__ import annotations

import contextlib
import copy
import math
import os
import struct
import sys
import types
from pathlib import Path
from types import SimpleNamespace


def _unique_name(name, existing):
    if existing.get(name) is None:
        return name
    suffix = 1
    while existing.get("%s.%03d" % (name, suffix)) is not None:
        suffix += 1
    return "%s.%03d" % (name, suffix)


class _FakeProperty:
    def __init__(self, default=None, **_kwargs):
        self.default = default
        self.name = None

    def __set_name__(self, owner, name):
        self.name = name

    def __get__(self, obj, owner=None):
        if obj is None:
            return self
        return obj.__dict__.get(self.name, self.default)

    def __set__(self, obj, value):
        obj.__dict__[self.name] = value


def _bool_property(default=False, **kwargs):
    return _FakeProperty(bool(default), **kwargs)


def _int_property(default=0, **kwargs):
    return _FakeProperty(int(default), **kwargs)


def _string_property(default="", **kwargs):
    return _FakeProperty(str(default), **kwargs)


class FakeQuaternion:
    def __init__(self, euler):
        self.euler = euler

    def to_euler(self):
        return list(self.euler)


class FakeVector:
    def __init__(self, values):
        self.values = [float(value) for value in values]

    def __iter__(self):
        return iter(self.values)

    def __len__(self):
        return len(self.values)

    def __getitem__(self, index):
        return self.values[index]

    def __sub__(self, other):
        other_values = list(other)
        return FakeVector([a - b for a, b in zip(self.values, other_values)])

    @property
    def length(self):
        return math.sqrt(sum(value * value for value in self.values))

    def to_track_quat(self, _track, _up):
        x, y, z = self.values
        length = math.sqrt(x * x + y * y + z * z)
        if length <= 1e-12:
            return FakeQuaternion((0.0, 0.0, 0.0))
        x, y, z = x / length, y / length, z / length
        rotation_x = math.atan2(math.hypot(x, y), -z)
        rotation_z = math.atan2(-x, y) if math.hypot(x, y) > 1e-12 else 0.0
        return FakeQuaternion((rotation_x, 0.0, rotation_z))


class FakeMatrix:
    def __init__(self, translation=(0.0, 0.0, 0.0)):
        self.translation = FakeVector(translation)

    def copy(self):
        return FakeMatrix(self.translation.values)


class FakeID:
    id_type = "EMPTY"

    def __init__(self, name, id_type=None):
        self.name = name
        if id_type is not None:
            self.id_type = id_type
        self.users = 0

    def copy(self):
        return type(self)(self.name + " Copy")


class FakeMesh(FakeID):
    id_type = "MESH"

    def __init__(self, name):
        super().__init__(name)
        self.vertices = []
        self.edges = []
        self.polygons = []
        self.materials = []

    def from_pydata(self, vertices, edges, faces):
        self.vertices = [SimpleNamespace(co=list(vertex)) for vertex in vertices]
        self.polygons = [
            SimpleNamespace(vertices=list(face), material_index=0) for face in faces
        ]
        edge_pairs = [tuple(edge) for edge in (edges or [])]
        if not edge_pairs:
            seen = set()
            for polygon in self.polygons:
                polygon_vertices = list(polygon.vertices)
                for index, vertex in enumerate(polygon_vertices):
                    pair = tuple(sorted((vertex, polygon_vertices[(index + 1) % len(polygon_vertices)])))
                    if pair not in seen:
                        seen.add(pair)
                        edge_pairs.append(pair)
        self.edges = [SimpleNamespace(vertices=tuple(edge)) for edge in edge_pairs]

    def validate(self, verbose=False, clean_customdata=True):
        return False

    def update(self):
        return None

    def copy(self):
        clone = FakeMesh(self.name + " Copy")
        clone.vertices = [SimpleNamespace(co=list(vertex.co)) for vertex in self.vertices]
        clone.edges = [SimpleNamespace(vertices=tuple(edge.vertices)) for edge in self.edges]
        clone.polygons = [
            SimpleNamespace(vertices=list(polygon.vertices), material_index=polygon.material_index)
            for polygon in self.polygons
        ]
        clone.materials = list(self.materials)
        return clone


class FakeLight(FakeID):
    id_type = "LIGHT"

    def __init__(self, name, light_type="POINT"):
        super().__init__(name)
        self.type = light_type
        self.energy = 10.0
        self.color = [1.0, 1.0, 1.0]
        if light_type == "AREA":
            self.size = 1.0
        elif light_type in {"POINT", "SPOT"}:
            self.shadow_soft_size = 0.25
        elif light_type == "SUN":
            self.angle = 0.00918
        self.spot_size = math.radians(45.0)
        self.spot_blend = 0.15
        self.use_shadow = True

    def copy(self):
        clone = FakeLight(self.name + " Copy", self.type)
        for key in ("energy", "spot_size", "spot_blend", "use_shadow"):
            setattr(clone, key, getattr(self, key))
        clone.color = list(self.color)
        for key in ("size", "shadow_soft_size", "angle"):
            if hasattr(self, key):
                setattr(clone, key, getattr(self, key))
        return clone


class FakeCamera(FakeID):
    id_type = "CAMERA"

    def __init__(self, name):
        super().__init__(name)
        self.lens = 50.0
        self.sensor_width = 36.0
        self.sensor_fit = "AUTO"
        self.type = "PERSP"
        self.ortho_scale = 6.0
        self.clip_start = 0.1
        self.clip_end = 1000.0

    def copy(self):
        clone = FakeCamera(self.name + " Copy")
        for key in ("lens", "sensor_width", "sensor_fit", "type", "ortho_scale", "clip_start", "clip_end"):
            setattr(clone, key, getattr(self, key))
        return clone


class FakeSocket:
    def __init__(self, node, name, default_value=None, socket_type="VALUE"):
        self.node = node
        self.name = name
        self.default_value = default_value
        self.type = socket_type

    def __repr__(self):
        return "FakeSocket(%r)" % self.name


class FakeSocketCollection:
    def __init__(self, sockets):
        self._sockets = list(sockets)

    def get(self, name, default=None):
        for socket in self._sockets:
            if socket.name == name:
                return socket
        return default

    def __getitem__(self, key):
        if isinstance(key, (int, slice)):
            return self._sockets[key]
        socket = self.get(key)
        if socket is None:
            raise KeyError(key)
        return socket

    def __iter__(self):
        return iter(self._sockets)

    def __len__(self):
        return len(self._sockets)


class FakeNode:
    def __init__(self, tree, node_type, bl_idname, inputs=(), outputs=()):
        self._tree = tree
        self.type = node_type
        self.bl_idname = bl_idname
        self.name = bl_idname
        self.label = ""
        self.location = [0.0, 0.0]
        self.inputs = FakeSocketCollection(
            FakeSocket(self, name, default, socket_type) for name, default, socket_type in inputs
        )
        self.outputs = FakeSocketCollection(
            FakeSocket(self, name, None, socket_type) for name, socket_type in outputs
        )


class FakeNodeCollection:
    def __init__(self, tree):
        self._tree = tree
        self._nodes = []

    def new(self, type, **_kwargs):
        if not isinstance(type, str) or not type:
            raise TypeError("Node type must be a non-empty string.")
        if type == "ShaderNodeBsdfPrincipled":
            node = FakeNode(
                self._tree,
                "BSDF_PRINCIPLED",
                type,
                inputs=[
                    ("Base Color", [0.8, 0.8, 0.8, 1.0], "RGBA"),
                    ("Metallic", 0.0, "VALUE"),
                    ("Roughness", 0.5, "VALUE"),
                    ("IOR", 1.45, "VALUE"),
                    ("Alpha", 1.0, "VALUE"),
                    ("Normal", [0.0, 0.0, 0.0], "VECTOR"),
                    ("Specular IOR Level", 0.5, "VALUE"),
                    ("Emission Color", [0.0, 0.0, 0.0, 1.0], "RGBA"),
                    ("Emission Strength", 1.0, "VALUE"),
                    ("Transmission Weight", 0.0, "VALUE"),
                ],
                outputs=[("BSDF", "SHADER")],
            )
        elif type == "ShaderNodeOutputMaterial":
            node = FakeNode(
                self._tree,
                "OUTPUT_MATERIAL",
                type,
                inputs=[("Surface", None, "SHADER"), ("Volume", None, "SHADER"), ("Displacement", None, "VECTOR")],
            )
        elif type == "ShaderNodeBackground":
            node = FakeNode(
                self._tree,
                "BACKGROUND",
                type,
                inputs=[("Color", [0.05, 0.05, 0.05, 1.0], "RGBA"), ("Strength", 1.0, "VALUE")],
                outputs=[("Background", "SHADER")],
            )
        elif type == "ShaderNodeOutputWorld":
            node = FakeNode(
                self._tree,
                "OUTPUT_WORLD",
                type,
                inputs=[("Surface", None, "SHADER"), ("Volume", None, "SHADER")],
            )
        elif type == "ShaderNodeTexNoise":
            node = FakeNode(
                self._tree,
                "TEX_NOISE",
                type,
                inputs=[("Scale", 5.0, "VALUE"), ("Detail", 2.0, "VALUE")],
                outputs=[("Fac", "VALUE"), ("Color", "RGBA")],
            )
        elif type == "ShaderNodeTexImage":
            node = FakeNode(
                self._tree,
                "TEX_IMAGE",
                type,
                inputs=[("Vector", [0.0, 0.0, 0.0], "VECTOR")],
                outputs=[("Color", "RGBA"), ("Alpha", "VALUE")],
            )
        else:
            node = FakeNode(self._tree, type.replace("ShaderNode", "").upper(), type)
        default_names = {
            "ShaderNodeBsdfPrincipled": "Principled BSDF",
            "ShaderNodeOutputMaterial": "Material Output",
            "ShaderNodeBackground": "Background",
            "ShaderNodeOutputWorld": "World Output",
            "ShaderNodeTexNoise": "Noise Texture",
            "ShaderNodeTexImage": "Image Texture",
        }
        node.name = _unique_name(default_names.get(type, node.bl_idname), self)
        self._nodes.append(node)
        return node

    def remove(self, node):
        self._nodes.remove(node)
        self._tree.links._links = [
            link for link in self._tree.links._links if link.from_node is not node and link.to_node is not node
        ]

    def get(self, name, default=None):
        for node in self._nodes:
            if node.name == name:
                return node
        return default

    def __iter__(self):
        return iter(self._nodes)

    def __len__(self):
        return len(self._nodes)

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._nodes[key]
        node = self.get(key)
        if node is None:
            raise KeyError(key)
        return node


class FakeLink:
    def __init__(self, from_socket, to_socket):
        self.from_socket = from_socket
        self.to_socket = to_socket
        self.from_node = from_socket.node
        self.to_node = to_socket.node


class FakeLinkCollection:
    def __init__(self, tree):
        self._tree = tree
        self._links = []

    def new(self, from_socket, to_socket):
        self._links = [link for link in self._links if link.to_socket is not to_socket]
        link = FakeLink(from_socket, to_socket)
        self._links.append(link)
        return link

    def __iter__(self):
        return iter(self._links)

    def __len__(self):
        return len(self._links)

    def __getitem__(self, index):
        return self._links[index]


class FakeNodeTree:
    def __init__(self):
        self.nodes = FakeNodeCollection(self)
        self.links = FakeLinkCollection(self)

    def add_default_material_nodes(self):
        principled = self.nodes.new("ShaderNodeBsdfPrincipled")
        output = self.nodes.new("ShaderNodeOutputMaterial")
        self.links.new(principled.outputs["BSDF"], output.inputs["Surface"])
        return principled

    def add_default_world_nodes(self):
        background = self.nodes.new("ShaderNodeBackground")
        output = self.nodes.new("ShaderNodeOutputWorld")
        self.links.new(background.outputs["Background"], output.inputs["Surface"])
        return background


class FakeMaterial(FakeID):
    id_type = "MATERIAL"

    def __init__(self, name):
        super().__init__(name)
        self.diffuse_color = [0.8, 0.8, 0.8, 1.0]
        self._use_nodes = False
        self.node_tree = None

    @property
    def use_nodes(self):
        return self._use_nodes

    @use_nodes.setter
    def use_nodes(self, value):
        value = bool(value)
        if value and self.node_tree is None:
            self.node_tree = FakeNodeTree()
            self.node_tree.add_default_material_nodes()
        self._use_nodes = value


class FakeWorld(FakeID):
    id_type = "WORLD"

    def __init__(self, name):
        super().__init__(name)
        self.color = [0.05, 0.05, 0.05]
        self._use_nodes = False
        self.node_tree = None

    @property
    def use_nodes(self):
        return self._use_nodes

    @use_nodes.setter
    def use_nodes(self, value):
        value = bool(value)
        if value and self.node_tree is None:
            self.node_tree = FakeNodeTree()
            self.node_tree.add_default_world_nodes()
        self._use_nodes = value


class FakeFCurve:
    def __init__(self, data_path, array_index):
        self.data_path = data_path
        self.array_index = array_index
        self.keyframe_points = FakeKeyframePoints()


class FakeKeyframePoint:
    def __init__(self, frame, value):
        self.co = [float(frame), float(value)]
        self.interpolation = "BEZIER"


class FakeKeyframePoints:
    def __init__(self):
        self._points = []

    def insert(self, frame, value):
        for point in self._points:
            if abs(point.co[0] - frame) < 1e-6:
                point.co[1] = float(value)
                return point
        point = FakeKeyframePoint(frame, value)
        self._points.append(point)
        return point

    def remove(self, point):
        self._points.remove(point)

    def __iter__(self):
        return iter(self._points)

    def __len__(self):
        return len(self._points)

    def __getitem__(self, index):
        return self._points[index]


class FakeAction(FakeID):
    id_type = "ACTION"

    def __init__(self, name):
        super().__init__(name)
        self.fcurves = []

    @property
    def frame_range(self):
        frames = [
            point.co[0]
            for fcurve in self.fcurves
            for point in fcurve.keyframe_points
        ]
        if not frames:
            return None
        return [min(frames), max(frames)]

    def fcurve_for(self, data_path, array_index):
        for fcurve in self.fcurves:
            if fcurve.data_path == data_path and fcurve.array_index == array_index:
                return fcurve
        fcurve = FakeFCurve(data_path, array_index)
        self.fcurves.append(fcurve)
        return fcurve


class FakeAnimationData:
    def __init__(self, owner):
        self.owner = owner
        self.action = None


class FakeModifier:
    def __init__(self, name, modifier_type):
        self.name = name
        self.type = modifier_type
        self.show_viewport = True
        self.show_render = True
        self.count = 2
        self.relative_offset_displace = [1.0, 0.0, 0.0]
        self.constant_offset_displace = [0.0, 0.0, 0.0]
        self.use_constant_offset = False
        self.use_relative_offset = True
        self.width = 0.1
        self.segments = 2
        self.levels = 1
        self.render_levels = 2
        self.ratio = 0.5
        self.strength = 0.5
        self.mid_level = 0.0
        self.thickness = 0.01
        self.offset = 0.0
        self.operation = "DIFFERENCE"
        self.solver = "EXACT"
        self.angle_limit = math.radians(30.0)
        self.use_axis = [True, True, True]
        self.factor = 0.5
        self.iterations = 1
        self.merge_threshold = 0.001
        self.distance = 0.01
        self.amount = 0.1
        self.mode = "SIMPLE"
        self.deform_method = "TWIST"
        self.decimate_type = "COLLAPSE"
        self.use_collapse_triangulate = False
        self.link = "OBJECT"
        self.use_clamp = False
        self.use_mirror_merge = True
        self.split_angle = math.radians(30.0)
        self.solidify_mode = "EXTRUDE"
        self.use_even_offset = False
        self.use_rim = True
        self.material_offset = 0
        self.use_only_vertices = False
        self.object = None
        self.target = None
        self.collection = None


class FakeModifierList:
    def __init__(self, owner):
        self.owner = owner
        self._items = []

    def new(self, name, type):
        modifier_type = str(type).upper()
        allowed = {"SUBSURF", "BEVEL", "ARRAY", "SOLIDIFY", "BOOLEAN", "MIRROR", "DECIMATE", "TRIANGULATE"}
        if modifier_type not in allowed:
            raise TypeError("Unsupported modifier type %r" % type)
        modifier = FakeModifier(name or modifier_type.title(), modifier_type)
        self._items.append(modifier)
        return modifier

    def get(self, name, default=None):
        for modifier in self._items:
            if modifier.name == name:
                return modifier
        return default

    def remove(self, modifier):
        self._items.remove(modifier)

    def __iter__(self):
        return iter(self._items)

    def __len__(self):
        return len(self._items)

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._items[key]
        modifier = self.get(key)
        if modifier is None:
            raise KeyError(key)
        return modifier


class FakeObject(FakeID):
    id_type = "OBJECT"

    def __init__(self, name, data=None, world_state=None):
        super().__init__(name)
        self.data = data
        self._world_state = world_state
        self.location = [0.0, 0.0, 0.0]
        self.rotation_euler = [0.0, 0.0, 0.0]
        self.rotation_quaternion = [1.0, 0.0, 0.0, 0.0]
        self.rotation_axis_angle = [0.0, 0.0, 1.0, 0.0]
        self.rotation_mode = "XYZ"
        self.scale = [1.0, 1.0, 1.0]
        self.color = [1.0, 1.0, 1.0, 1.0]
        self.parent = None
        self.children = []
        self._collections = []
        self.hide_viewport = False
        self.hide_render = False
        self.hide_select = False
        self._selected = False
        self.mode = "OBJECT"
        self.modifiers = FakeModifierList(self)
        self.animation_data = None
        self.active_material = None
        self._matrix_world = FakeMatrix()

    @property
    def type(self):
        return getattr(self.data, "id_type", "EMPTY") if self.data is not None else "EMPTY"

    @property
    def users_collection(self):
        return list(self._collections)

    @property
    def matrix_world(self):
        self._matrix_world.translation = FakeVector(self.location)
        return self._matrix_world

    @matrix_world.setter
    def matrix_world(self, value):
        self._matrix_world = value
        self.location = [float(component) for component in value.translation]

    @property
    def dimensions(self):
        if self.type == "MESH" and self.data is not None and self.data.vertices:
            minimum = [min(vertex.co[index] for vertex in self.data.vertices) for index in range(3)]
            maximum = [max(vertex.co[index] for vertex in self.data.vertices) for index in range(3)]
            return [maximum[index] - minimum[index] for index in range(3)]
        return [0.0, 0.0, 0.0]

    def select_get(self):
        return self._selected

    def select_set(self, value):
        self._selected = bool(value)
        if self._world_state is not None:
            selected = self._world_state.context.selected_objects
            if self._selected:
                if self not in selected:
                    selected.append(self)
            elif self in selected:
                selected.remove(self)

    def copy(self):
        base_name = self.name + " Copy"
        name = base_name
        if self._world_state is not None:
            suffix = 1
            while self._world_state.data.objects.get(name) is not None:
                name = "%s.%03d" % (base_name, suffix)
                suffix += 1
        clone = FakeObject(name, self.data, self._world_state)
        clone.data = self.data
        clone.location = list(self.location)
        clone.rotation_euler = list(self.rotation_euler)
        clone.rotation_quaternion = list(self.rotation_quaternion)
        clone.rotation_axis_angle = list(self.rotation_axis_angle)
        clone.rotation_mode = self.rotation_mode
        clone.scale = list(self.scale)
        clone.color = list(self.color)
        clone.hide_viewport = self.hide_viewport
        clone.hide_render = self.hide_render
        clone.hide_select = self.hide_select
        clone.matrix_world = FakeMatrix(self.location)
        if self._world_state is not None:
            self._world_state.data.objects._items.append(clone)
        return clone

    def keyframe_insert(self, data_path, frame=0, index=-1):
        if self.animation_data is None:
            self.animation_data = FakeAnimationData(self)
        if self.animation_data.action is None:
            action = self._world_state.data.actions.new(self.name + "Action")
            self.animation_data.action = action
        value = getattr(self, data_path)
        action = self.animation_data.action
        if index == -1:
            if isinstance(value, (list, tuple)):
                for component_index, component in enumerate(value):
                    action.fcurve_for(data_path, component_index).keyframe_points.insert(frame, component)
            else:
                action.fcurve_for(data_path, 0).keyframe_points.insert(frame, float(value))
        else:
            component = value[index] if isinstance(value, (list, tuple)) else value
            action.fcurve_for(data_path, index).keyframe_points.insert(frame, float(component))
        return True

    def animation_data_clear(self):
        self.animation_data = None


class FakeObjectCollection:
    def __init__(self, owner):
        self.owner = owner
        self._items = []

    def link(self, obj):
        if obj not in self._items:
            self._items.append(obj)
            if isinstance(self.owner, FakeCollection) and self.owner not in obj._collections:
                obj._collections.append(self.owner)

    def unlink(self, obj):
        if obj in self._items:
            self._items.remove(obj)
            if isinstance(self.owner, FakeCollection) and self.owner in obj._collections:
                obj._collections.remove(self.owner)

    def get(self, name, default=None):
        for obj in self._items:
            if obj.name == name:
                return obj
        return default

    def __contains__(self, item):
        if isinstance(item, str):
            return self.get(item) is not None
        return item in self._items

    def __iter__(self):
        return iter(self._items)

    def __len__(self):
        return len(self._items)

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._items[key]
        obj = self.get(key)
        if obj is None:
            raise KeyError(key)
        return obj


class FakeCollection(FakeID):
    id_type = "COLLECTION"

    def __init__(self, name):
        super().__init__(name)
        self._parent = None
        self.objects = FakeObjectCollection(self)
        self.children = FakeCollectionChildren(self)


class FakeCollectionChildren:
    def __init__(self, owner):
        self.owner = owner
        self._items = []

    def link(self, collection):
        if collection not in self._items:
            self._items.append(collection)
            collection._parent = self.owner

    def unlink(self, collection):
        if collection in self._items:
            self._items.remove(collection)
            collection._parent = None

    def __iter__(self):
        return iter(self._items)

    def __len__(self):
        return len(self._items)

    def __getitem__(self, index):
        return self._items[index]


class FakeScene(FakeID):
    id_type = "SCENE"

    def __init__(self, name):
        super().__init__(name)
        self.collection = FakeCollection(name + " Collection")
        self.collection._parent = None
        self.camera = None
        self.world = None
        self.frame_start = 1
        self.frame_end = 250
        self.frame_current = 1
        self.render = SimpleNamespace(
            engine="BLENDER_EEVEE",
            resolution_x=1920,
            resolution_y=1080,
            resolution_percentage=100,
            film_transparent=False,
            filepath="/tmp/",
            use_file_extension=True,
            fps=24,
            fps_base=1.0,
            image_settings=SimpleNamespace(file_format="PNG", color_mode="RGBA"),
        )
        self.cycles = SimpleNamespace(samples=128, device="CPU")
        self.eevee = SimpleNamespace(taa_render_samples=64)
        self.unit_settings = SimpleNamespace(system="METRIC", scale_length=1.0)
        self.view_settings = SimpleNamespace(view_transform="AgX", look="None")

    @property
    def objects(self):
        collected = []

        def visit(collection):
            for obj in collection.objects:
                if obj not in collected:
                    collected.append(obj)
            for child in collection.children:
                visit(child)

        visit(self.collection)
        return FakeSceneObjects(collected)


class FakeSceneObjects:
    def __init__(self, items):
        self._items = items

    def get(self, name, default=None):
        for obj in self._items:
            if obj.name == name:
                return obj
        return default

    def __iter__(self):
        return iter(self._items)

    def __len__(self):
        return len(self._items)

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._items[key]
        obj = self.get(key)
        if obj is None:
            raise KeyError(key)
        return obj


class FakeIDCollection:
    def __init__(self, factory):
        self._factory = factory
        self._items = []

    def new(self, name=None, *args, **kwargs):
        base = name if name is not None else self._factory.__name__
        unique = base
        suffix = 1
        while self.get(unique) is not None:
            unique = "%s.%03d" % (base, suffix)
            suffix += 1
        item = self._factory(unique, *args, **kwargs)
        self._items.append(item)
        return item

    def get(self, name, default=None):
        for item in self._items:
            if item.name == name:
                return item
        return default

    def __contains__(self, item):
        if isinstance(item, str):
            return self.get(item) is not None
        return item in self._items

    def remove(self, item, do_unlink=True):
        if item in self._items:
            self._items.remove(item)
        for obj in list(getattr(item, "objects", [])):
            item.objects.unlink(obj)

    def __iter__(self):
        return iter(self._items)

    def __len__(self):
        return len(self._items)

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._items[key]
        item = self.get(key)
        if item is None:
            raise KeyError(key)
        return item


class FakeMeshCollection(FakeIDCollection):
    def __init__(self):
        super().__init__(FakeMesh)


class FakeObjectDataCollection(FakeIDCollection):
    def __init__(self, world_state):
        self._world_state = world_state
        super().__init__(lambda name, data=None: FakeObject(name, data, world_state))

    def remove(self, item, do_unlink=True):
        if do_unlink:
            for collection in list(getattr(item, "_collections", [])):
                collection.objects.unlink(item)
            context = getattr(self._world_state, "context", None)
            if context is not None:
                if item in context.selected_objects:
                    context.selected_objects.remove(item)
                if context.view_layer.objects.active is item:
                    context.view_layer.objects.active = None
        super().remove(item, do_unlink=do_unlink)


class FakeCollectionDataCollection(FakeIDCollection):
    def __init__(self):
        super().__init__(FakeCollection)

    def remove(self, item, do_unlink=True):
        parent = getattr(item, "_parent", None)
        if parent is not None:
            try:
                parent.children.unlink(item)
            except Exception:
                pass
        for obj in list(item.objects):
            item.objects.unlink(obj)
        super().remove(item, do_unlink=do_unlink)


class FakeActionCollection(FakeIDCollection):
    def __init__(self):
        super().__init__(FakeAction)


class FakeMaterialCollection(FakeIDCollection):
    def __init__(self):
        super().__init__(FakeMaterial)


class FakeLightCollection(FakeIDCollection):
    def __init__(self):
        super().__init__(FakeLight)


class FakeCameraCollection(FakeIDCollection):
    def __init__(self):
        super().__init__(FakeCamera)


class FakeWorldCollection(FakeIDCollection):
    def __init__(self):
        super().__init__(FakeWorld)


class FakeData:
    def __init__(self, world_state):
        self._world_state = world_state
        self.scenes = FakeIDCollection(FakeScene)
        self.objects = FakeObjectDataCollection(world_state)
        self.meshes = FakeMeshCollection()
        self.collections = FakeCollectionDataCollection()
        self.materials = FakeMaterialCollection()
        self.cameras = FakeCameraCollection()
        self.lights = FakeLightCollection()
        self.worlds = FakeWorldCollection()
        self.actions = FakeActionCollection()
        self.images = FakeIDCollection(FakeImage)
        self.libraries = FakeIDCollection(FakeLibrary)
        self.movieclips = FakeIDCollection(FakeClip)
        self.sounds = FakeIDCollection(FakeSound)
        self.cache_files = FakeIDCollection(FakeCacheFile)
        self.fonts = FakeIDCollection(FakeFont)
        self.volumes = FakeIDCollection(FakeVolume)
        self.filepath = ""
        self.is_dirty = False
        self.is_saved = False
        self.version = [306, 0, 0]


class FakeImage(FakeID):
    id_type = "IMAGE"


class FakeLibrary(FakeID):
    id_type = "LIBRARY"

    def __init__(self, name, filepath=""):
        super().__init__(name)
        self.filepath = filepath


class FakeClip(FakeID):
    id_type = "MOVIECLIP"

    def __init__(self, name):
        super().__init__(name)
        self.filepath = ""


class FakeSound(FakeID):
    id_type = "SOUND"

    def __init__(self, name):
        super().__init__(name)
        self.filepath = ""
        self.packed_file = None


class FakeCacheFile(FakeID):
    id_type = "CACHEFILE"

    def __init__(self, name):
        super().__init__(name)
        self.filepath = ""


class FakeFont(FakeID):
    id_type = "FONT"

    def __init__(self, name):
        super().__init__(name)
        self.filepath = ""
        self.packed_file = None


class FakeVolume(FakeID):
    id_type = "VOLUME"

    def __init__(self, name):
        super().__init__(name)
        self.filepath = ""


class FakeViewLayerObjects:
    def __init__(self, state):
        self._state = state
        self.active = None


class FakeContext:
    def __init__(self, state):
        self._state = state
        self.scene = None
        self.view_layer = SimpleNamespace(objects=FakeViewLayerObjects(state))
        self.window = SimpleNamespace(area=None, region=None)
        self.selected_objects = []
        self.preferences = SimpleNamespace(addons={})

    @property
    def object(self):
        return self.view_layer.objects.active

    @contextlib.contextmanager
    def temp_override(self, **_kwargs):
        yield self


class FakeTimerRegistry:
    def __init__(self):
        self.registered = []

    def register(self, function, first_interval=0.0, persistent=False):
        if function in self.registered:
            raise ValueError("Function is already registered")
        self.registered.append(function)

    def is_registered(self, function):
        return function in self.registered

    def unregister(self, function):
        self.registered.remove(function)


# ---------------------------------------------------------------------------
# bmesh fake


class BMVert:
    def __init__(self, co):
        self.co = [float(value) for value in co]
        self.index = -1


class BMEdge:
    def __init__(self, verts):
        self.verts = tuple(verts)
        self.index = -1


class BMFace:
    def __init__(self, verts, material_index=0):
        self.verts = list(verts)
        self.material_index = material_index
        self.index = -1


class _BMSequence:
    def __init__(self, items=None):
        self._items = list(items or [])

    def ensure_lookup_table(self):
        for index, item in enumerate(self._items):
            item.index = index

    def new(self, value):
        raise NotImplementedError

    def __iter__(self):
        return iter(self._items)

    def __len__(self):
        return len(self._items)

    def __getitem__(self, key):
        if isinstance(key, slice):
            return self._items[key]
        return self._items[key]

    def __contains__(self, item):
        return item in self._items

    def remove(self, item):
        self._items.remove(item)


class BMVertSeq(_BMSequence):
    def new(self, co):
        vertex = BMVert(co)
        self._items.append(vertex)
        self.ensure_lookup_table()
        return vertex


class BMEdgeSeq(_BMSequence):
    def new(self, verts):
        pair = tuple(verts)
        if len(pair) != 2 or pair[0] is pair[1]:
            raise ValueError("An edge requires two distinct vertices.")
        for edge in self._items:
            if set(edge.verts) == set(pair):
                raise ValueError("Edge already exists.")
        edge = BMEdge(pair)
        self._items.append(edge)
        self.ensure_lookup_table()
        return edge


class BMFaceSeq(_BMSequence):
    def new(self, verts):
        verts = list(verts)
        if len(verts) < 3:
            raise ValueError("A face requires at least three vertices.")
        if len(set(id(vertex) for vertex in verts)) != len(verts):
            raise ValueError("A face cannot repeat a vertex.")
        wanted = set(id(vertex) for vertex in verts)
        for face in self._items:
            if set(id(vertex) for vertex in face.verts) == wanted:
                raise ValueError("Face already exists.")
        face = BMFace(verts)
        self._items.append(face)
        self.ensure_lookup_table()
        return face


class FakeBMesh:
    def __init__(self):
        self.verts = BMVertSeq()
        self.edges = BMEdgeSeq()
        self.faces = BMFaceSeq()

    def from_mesh(self, mesh):
        self.verts = BMVertSeq([BMVert(vertex.co) for vertex in mesh.vertices])
        self.verts.ensure_lookup_table()
        self.edges = BMEdgeSeq(
            [BMEdge((self.verts[edge.vertices[0]], self.verts[edge.vertices[1]])) for edge in mesh.edges]
        )
        self.edges.ensure_lookup_table()
        self.faces = BMFaceSeq(
            [
                BMFace(
                    [self.verts[index] for index in polygon.vertices],
                    material_index=polygon.material_index,
                )
                for polygon in mesh.polygons
            ]
        )
        self.faces.ensure_lookup_table()

    def to_mesh(self, mesh):
        vertex_indices = {}
        vertices = []
        for index, vertex in enumerate(self.verts):
            vertex_indices[id(vertex)] = index
            vertex.index = index
            vertices.append(list(vertex.co))
        edges = []
        for edge in self.edges:
            first = vertex_indices.get(id(edge.verts[0]))
            second = vertex_indices.get(id(edge.verts[1]))
            if first is not None and second is not None and first != second:
                pair = tuple(sorted((first, second)))
                if pair not in edges:
                    edges.append(pair)
        polygons = []
        polygon_materials = []
        for face in self.faces:
            indices = [vertex_indices.get(id(vertex)) for vertex in face.verts]
            if all(index is not None for index in indices) and len(set(indices)) >= 3:
                polygons.append(indices)
                polygon_materials.append(getattr(face, "material_index", 0))
        mesh.vertices = [SimpleNamespace(co=co) for co in vertices]
        mesh.edges = [SimpleNamespace(vertices=edge) for edge in edges]
        mesh.polygons = [
            SimpleNamespace(vertices=polygon, material_index=material_index)
            for polygon, material_index in zip(polygons, polygon_materials)
        ]

    def normal_update(self):
        return None

    def free(self):
        return None


def _cleanup_bmesh_after_delete(bm):
    remaining_edges = []
    for face in bm.faces:
        pairs = list(zip(face.verts, face.verts[1:] + face.verts[:1]))
        for pair in pairs:
            existing = None
            for edge in bm.edges:
                if set(edge.verts) == set(pair):
                    existing = edge
                    break
            if existing is not None and existing not in remaining_edges:
                remaining_edges.append(existing)
    bm.edges = BMEdgeSeq(remaining_edges)
    used_verts = set()
    for edge in bm.edges:
        used_verts.update(id(vertex) for vertex in edge.verts)
    for face in bm.faces:
        used_verts.update(id(vertex) for vertex in face.verts)
    bm.verts = BMVertSeq([vertex for vertex in bm.verts if id(vertex) in used_verts])
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()


def _delete_geometry(bm, geom, context):
    selected = list(geom)
    if context == "VERTS":
        remove_verts = {id(item) for item in selected}
        bm.faces = BMFaceSeq(
            [face for face in bm.faces if not any(id(vertex) in remove_verts for vertex in face.verts)]
        )
        bm.edges = BMEdgeSeq(
            [edge for edge in bm.edges if not any(id(vertex) in remove_verts for vertex in edge.verts)]
        )
        bm.verts = BMVertSeq([vertex for vertex in bm.verts if id(vertex) not in remove_verts])
    elif context == "EDGES":
        remove_edges = {id(item) for item in selected}
        removed_pairs = set()
        for edge in selected:
            removed_pairs.add(frozenset(id(vertex) for vertex in edge.verts))
        bm.faces = BMFaceSeq(
            [
                face
                for face in bm.faces
                if not any(
                    frozenset((id(face.verts[index]), id(face.verts[(index + 1) % len(face.verts)]))) in removed_pairs
                    for index in range(len(face.verts))
                )
            ]
        )
        bm.edges = BMEdgeSeq([edge for edge in bm.edges if id(edge) not in remove_edges])
    elif context in {"FACES", "FACES_ONLY", "FACES_KEEP_BOUNDARY"}:
        remove_faces = {id(item) for item in selected}
        bm.faces = BMFaceSeq([face for face in bm.faces if id(face) not in remove_faces])
        if context == "FACES":
            _cleanup_bmesh_after_delete(bm)
    else:
        raise ValueError("Unsupported delete context: %s" % context)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()


def _subdivide_edges(bm, edges, cuts=1, use_grid_fill=False):
    selected_pairs = {frozenset((id(edge.verts[0]), id(edge.verts[1]))) for edge in edges}
    new_faces = []
    for face in list(bm.faces):
        affected = any(
            frozenset((id(face.verts[index]), id(face.verts[(index + 1) % len(face.verts)]))) in selected_pairs
            for index in range(len(face.verts))
        )
        if not affected:
            new_faces.append(face)
            continue
        center_co = [
            sum(vertex.co[index] for vertex in face.verts) / len(face.verts) for index in range(3)
        ]
        center = bm.verts.new(center_co)
        for index in range(len(face.verts)):
            new_faces.append(
                BMFace([face.verts[index], face.verts[(index + 1) % len(face.verts)], center], face.material_index)
            )
    bm.faces = BMFaceSeq(new_faces)
    _rebuild_edges_for_faces(bm)
    return {"geom": [face for face in bm.faces]}


def _rebuild_edges_for_faces(bm):
    existing = list(bm.edges)
    pairs = set()
    for face in bm.faces:
        for index, vertex in enumerate(face.verts):
            pair = (id(vertex), id(face.verts[(index + 1) % len(face.verts)]))
            pairs.add(frozenset(pair))
    kept = []
    seen = set()
    for edge in existing:
        key = frozenset(id(vertex) for vertex in edge.verts)
        if key in pairs and key not in seen:
            kept.append(edge)
            seen.add(key)
    for face in bm.faces:
        for index, vertex in enumerate(face.verts):
            other = face.verts[(index + 1) % len(face.verts)]
            key = frozenset((id(vertex), id(other)))
            if key not in seen:
                kept.append(BMEdge((vertex, other)))
                seen.add(key)
    bm.edges = BMEdgeSeq(kept)
    bm.edges.ensure_lookup_table()


def _triangulate(bm, faces):
    selected = set(id(face) for face in faces)
    new_faces = []
    for face in bm.faces:
        if id(face) not in selected or len(face.verts) < 4:
            new_faces.append(face)
            continue
        for index in range(1, len(face.verts) - 1):
            new_faces.append(
                BMFace([face.verts[0], face.verts[index], face.verts[index + 1]], face.material_index)
            )
    bm.faces = BMFaceSeq(new_faces)
    _rebuild_edges_for_faces(bm)
    return {"geom": [face for face in bm.faces]}


def _extrude_face_region(bm, geom):
    faces = [item for item in geom if isinstance(item, BMFace)]
    vertex_map = {}
    new_verts = []
    new_faces = []
    for face in faces:
        duplicated = []
        for vertex in face.verts:
            key = id(vertex)
            if key not in vertex_map:
                clone = bm.verts.new(vertex.co)
                vertex_map[key] = clone
                new_verts.append(clone)
            duplicated.append(vertex_map[key])
        new_face = BMFace(duplicated, face.material_index)
        bm.faces._items.append(new_face)
        new_faces.append(new_face)
        for index, vertex in enumerate(face.verts):
            next_vertex = face.verts[(index + 1) % len(face.verts)]
            side_face = BMFace(
                [vertex, next_vertex, vertex_map[id(next_vertex)], vertex_map[id(vertex)]],
                face.material_index,
            )
            bm.faces._items.append(side_face)
            new_faces.append(side_face)
    _rebuild_edges_for_faces(bm)
    bm.faces.ensure_lookup_table()
    return {"geom": new_verts + new_faces}


def _translate(bm, verts, vec):
    for vertex in verts:
        for index in range(3):
            vertex.co[index] += float(vec[index])


def _remove_doubles(bm, verts, dist):
    unique = []
    remap = {}
    for vertex in list(verts):
        match = None
        for candidate in unique:
            if math.dist(vertex.co, candidate.co) <= dist:
                match = candidate
                break
        if match is None:
            unique.append(vertex)
            remap[id(vertex)] = vertex
        else:
            remap[id(vertex)] = match
    for edge in list(bm.edges):
        edge.verts = tuple(remap.get(id(vertex), vertex) for vertex in edge.verts)
    for face in list(bm.faces):
        face.verts = [remap.get(id(vertex), vertex) for vertex in face.verts]
    bm.verts = BMVertSeq(list({id(vertex): vertex for vertex in unique}.values()))
    bm.edges = BMEdgeSeq(
        [edge for edge in bm.edges if edge.verts[0] is not edge.verts[1]]
    )
    bm.faces = BMFaceSeq(
        [
            face
            for face in bm.faces
            if len({id(vertex) for vertex in face.verts}) == len(face.verts) and len(face.verts) >= 3
        ]
    )
    _rebuild_edges_for_faces(bm)
    return {"geom": [vertex for vertex in bm.verts]}


# ---------------------------------------------------------------------------
# bpy operators


def _install_ops(bpy_module, state):
    def finish(_result=None):
        return {"FINISHED"}

    def save_as_mainfile(filepath=None, copy=False, **_kwargs):
        target = filepath or state.data.filepath
        if not target:
            raise RuntimeError("No filepath specified.")
        Path(target).write_bytes(b"fake blend file")
        if not copy:
            state.data.filepath = target
            state.data.is_dirty = False
            state.data.is_saved = True
        return {"FINISHED"}

    def save_mainfile(filepath=None, copy=False, **_kwargs):
        target = filepath or state.data.filepath
        if not target:
            raise RuntimeError("No filepath specified.")
        Path(target).write_bytes(b"fake blend file")
        if not copy:
            state.data.is_dirty = False
            state.data.is_saved = True
        return {"FINISHED"}

    def open_mainfile(filepath=None, load_ui=False, use_scripts=False, **_kwargs):
        if not filepath or not os.path.isfile(filepath):
            raise RuntimeError("File not found: %s" % filepath)
        state.data.filepath = filepath
        state.data.is_dirty = False
        state.data.is_saved = True
        return {"FINISHED"}

    def mode_set(mode="OBJECT", **_kwargs):
        active = state.context.view_layer.objects.active
        if active is None:
            raise RuntimeError("No active object.")
        active.mode = mode
        return {"FINISHED"}

    def modifier_apply(modifier=None, **_kwargs):
        active = state.context.view_layer.objects.active
        if active is None:
            raise RuntimeError("No active object.")
        target = active.modifiers.get(modifier)
        if target is None:
            raise RuntimeError("Modifier not found.")
        active.modifiers.remove(target)
        return {"FINISHED"}

    def screenshot(filepath=None, **_kwargs):
        if not filepath:
            raise TypeError("filepath is required")
        Path(filepath).write_bytes(
            b"\x89PNG\r\n\x1a\n" + b"\x00" * 8 + struct.pack(">II", 1280, 720)
        )
        return {"FINISHED"}

    def render(write_still=False, **_kwargs):
        if write_still:
            path = state.context.scene.render.filepath
            Path(path).write_bytes(
                b"\x89PNG\r\n\x1a\n" + b"\x00" * 8 + struct.pack(">II", 640, 480)
            )
        return {"FINISHED"}

    def make_exporter(*accepted):
        def exporter(filepath=None, **kwargs):
            unexpected = set(kwargs) - set(accepted)
            if unexpected:
                raise TypeError("Unexpected keyword argument: %s" % sorted(unexpected)[0])
            if not filepath:
                raise TypeError("filepath is required")
            Path(filepath).write_bytes(b"export")
            return {"FINISHED"}
        return exporter

    def make_importer(*accepted):
        def importer(filepath=None, **kwargs):
            unexpected = set(kwargs) - set(accepted)
            if unexpected:
                raise TypeError("Unexpected keyword argument: %s" % sorted(unexpected)[0])
            if not filepath or not os.path.isfile(filepath):
                raise RuntimeError("Import file not found.")
            state.data.objects.new("Imported Object", None)
            return {"FINISHED"}
        return importer

    def userpref_show(*_args, **_kwargs):
        return {"FINISHED"}

    ops = SimpleNamespace(
        object=SimpleNamespace(mode_set=mode_set, modifier_apply=modifier_apply),
        wm=SimpleNamespace(
            save_as_mainfile=save_as_mainfile,
            save_mainfile=save_mainfile,
            open_mainfile=open_mainfile,
            obj_export=make_exporter("filepath", "export_selected_objects"),
            obj_import=make_importer("filepath"),
            usd_export=make_exporter("filepath", "selected_objects_only"),
            usd_import=make_importer("filepath"),
        ),
        export_scene=SimpleNamespace(
            gltf=make_exporter("filepath", "export_format", "use_selection"),
            fbx=make_exporter("filepath", "use_selection"),
            obj=make_exporter("filepath", "use_selection"),
        ),
        import_scene=SimpleNamespace(
            gltf=make_importer("filepath"),
            fbx=make_importer("filepath"),
            obj=make_importer("filepath"),
        ),
        screen=SimpleNamespace(screenshot=screenshot, userpref_show=userpref_show),
        render=SimpleNamespace(render=render),
    )
    bpy_module.ops = ops


class FakeBpyState:
    def __init__(self):
        self.bpy = None
        self.reset()

    def reset(self, version=(3, 6, 0), user_config=None):
        self.data = FakeData(self)
        scene = self.data.scenes.new("Scene")
        self.data.scene = scene
        world = self.data.worlds.new("World")
        scene.world = world
        camera_data = self.data.cameras.new("Camera")
        camera = self.data.objects.new("Camera", camera_data)
        camera.location = [7.3589, -6.9258, 4.9583]
        scene.collection.objects.link(camera)
        scene.camera = camera
        context = FakeContext(self)
        context.scene = scene
        self.context = context
        self.app = SimpleNamespace(
            version=tuple(version),
            version_string=".".join(str(part) for part in version),
            binary_path="/fake/blender",
            background=False,
            timers=FakeTimerRegistry(),
        )
        self.user_config = user_config or "/tmp/fake-blender-config"
        if self.bpy is not None:
            self._apply_to_bpy()

    def _apply_to_bpy(self):
        self.bpy.data = self.data
        self.bpy.context = self.context
        self.bpy.app = self.app
        _install_ops(self.bpy, self)

    def attach(self, bpy_module):
        self.bpy = bpy_module
        self._apply_to_bpy()


_installed = {}


def install_fake_blender():
    """Install fake bpy/bmesh/mathutils modules and return the state controller."""
    if "fake_blender_state" in sys.modules:
        state = sys.modules["fake_blender_state"]
        state.reset()
        return state

    state = FakeBpyState()

    bpy_module = types.ModuleType("bpy")
    bpy_module.__path__ = []
    state.attach(bpy_module)

    props = types.ModuleType("bpy.props")
    props.BoolProperty = _bool_property
    props.IntProperty = _int_property
    props.StringProperty = _string_property
    bpy_module.props = props

    bpy_types = types.ModuleType("bpy.types")
    bpy_types.AddonPreferences = type("AddonPreferences", (), {})
    bpy_types.Panel = type("Panel", (), {})
    bpy_types.Operator = type("Operator", (), {})
    bpy_module.types = bpy_types

    bpy_utils = types.ModuleType("bpy.utils")
    bpy_utils._registered = []

    def register_class(cls):
        if cls in bpy_utils._registered:
            raise RuntimeError("Class already registered")
        bpy_utils._registered.append(cls)
        cls.is_registered = True

    def unregister_class(cls):
        if cls not in bpy_utils._registered:
            raise RuntimeError("Class not registered")
        bpy_utils._registered.remove(cls)
        cls.is_registered = False

    def user_resource(resource, path=""):
        root = Path(state.user_config) / str(resource)
        if path:
            root = root / path
        return str(root)

    def blend_paths(absolute=False, packed=False, local=False):
        return []

    bpy_utils.register_class = register_class
    bpy_utils.unregister_class = unregister_class
    bpy_utils.user_resource = user_resource
    bpy_utils.blend_paths = blend_paths
    bpy_module.utils = bpy_utils

    bpy_path = types.ModuleType("bpy.path")
    bpy_path.abspath = lambda value: value
    bpy_module.path = bpy_path

    bmesh_module = types.ModuleType("bmesh")
    bmesh_module.new = FakeBMesh
    bmesh_types = types.ModuleType("bmesh.types")
    bmesh_types.BMVert = BMVert
    bmesh_types.BMEdge = BMEdge
    bmesh_types.BMFace = BMFace
    bmesh_module.types = bmesh_types
    bmesh_module.ops = SimpleNamespace(
        subdivide_edges=lambda bm, edges, cuts=1, use_grid_fill=False: _subdivide_edges(
            bm, edges, cuts, use_grid_fill
        ),
        triangulate=lambda bm, faces: _triangulate(bm, faces),
        recalc_face_normals=lambda bm, faces: {"geom": list(faces)},
        remove_doubles=lambda bm, verts, dist=0.001: _remove_doubles(bm, verts, dist),
        bevel=lambda bm, geom, offset, segments=1, profile=0.5, affect="EDGES": {"geom": list(geom)},
        extrude_face_region=lambda bm, geom: _extrude_face_region(bm, geom),
        translate=lambda bm, verts, vec: _translate(bm, verts, vec),
        delete=lambda bm, geom, context="FACES": _delete_geometry(bm, geom, context),
    )

    mathutils_module = types.ModuleType("mathutils")
    mathutils_module.Vector = FakeVector

    sys.modules["bpy"] = bpy_module
    sys.modules["bpy.props"] = props
    sys.modules["bpy.types"] = bpy_types
    sys.modules["bpy.utils"] = bpy_utils
    sys.modules["bpy.path"] = bpy_path
    sys.modules["bmesh"] = bmesh_module
    sys.modules["bmesh.types"] = bmesh_types
    sys.modules["mathutils"] = mathutils_module
    sys.modules["fake_blender_state"] = state
    return state
