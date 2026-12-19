"""Pure-Python mesh generators for stable Blender 3.x and 4.x behavior."""

import math


MAX_SEGMENTS = 128
MAX_SUBDIVISIONS = 5


def _positive(value, label, minimum=0.0001, maximum=1000.0):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("%s must be a finite number." % label)
    value = float(value)
    if not math.isfinite(value) or value < minimum or value > maximum:
        raise ValueError("%s must be between %s and %s." % (label, minimum, maximum))
    return value


def _segments(value, label, minimum=3, maximum=MAX_SEGMENTS):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("%s must be an integer." % label)
    if value < minimum or value > maximum:
        raise ValueError("%s must be between %d and %d." % (label, minimum, maximum))
    return value


def plane(size_x=2.0, size_y=2.0):
    half_x = _positive(size_x, "size_x") / 2.0
    half_y = _positive(size_y, "size_y") / 2.0
    vertices = [(-half_x, -half_y, 0.0), (half_x, -half_y, 0.0), (half_x, half_y, 0.0), (-half_x, half_y, 0.0)]
    return vertices, [(0, 1, 2, 3)]


def cube(size=2.0):
    half = _positive(size, "size") / 2.0
    vertices = [
        (-half, -half, -half), (half, -half, -half), (half, half, -half), (-half, half, -half),
        (-half, -half, half), (half, -half, half), (half, half, half), (-half, half, half),
    ]
    faces = [
        (0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1),
        (1, 5, 6, 2), (2, 6, 7, 3), (4, 0, 3, 7),
    ]
    return vertices, faces


def uv_sphere(radius=1.0, segments=32, rings=16):
    radius = _positive(radius, "radius")
    segments = _segments(segments, "segments", 3, MAX_SEGMENTS)
    rings = _segments(rings, "rings", 2, 64)
    vertices = [(0.0, 0.0, radius)]
    for ring_index in range(1, rings):
        theta = math.pi * ring_index / rings
        z = radius * math.cos(theta)
        ring_radius = radius * math.sin(theta)
        for segment in range(segments):
            phi = 2.0 * math.pi * segment / segments
            vertices.append((ring_radius * math.cos(phi), ring_radius * math.sin(phi), z))
    vertices.append((0.0, 0.0, -radius))

    faces = []
    for segment in range(segments):
        faces.append((0, 1 + segment, 1 + (segment + 1) % segments))
    for ring_index in range(rings - 2):
        start = 1 + ring_index * segments
        next_start = start + segments
        for segment in range(segments):
            next_segment = (segment + 1) % segments
            faces.append((start + segment, next_start + segment, next_start + next_segment, start + next_segment))
    bottom = len(vertices) - 1
    last_ring = 1 + (rings - 2) * segments
    for segment in range(segments):
        faces.append((bottom, last_ring + (segment + 1) % segments, last_ring + segment))
    return vertices, faces


def ico_sphere(radius=1.0, subdivisions=1):
    radius = _positive(radius, "radius")
    if isinstance(subdivisions, bool) or not isinstance(subdivisions, int):
        raise ValueError("subdivisions must be an integer.")
    if not 1 <= subdivisions <= MAX_SUBDIVISIONS:
        raise ValueError("subdivisions must be between 1 and %d." % MAX_SUBDIVISIONS)

    t = (1.0 + math.sqrt(5.0)) / 2.0
    base_vertices = [
        (-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0),
        (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
        (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1),
    ]
    vertices = []
    for x, y, z in base_vertices:
        length = math.sqrt(x * x + y * y + z * z)
        vertices.append((x / length * radius, y / length * radius, z / length * radius))
    faces = [
        (0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11),
        (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
        (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9),
        (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1),
    ]
    for _ in range(subdivisions - 1):
        midpoint_cache = {}

        def midpoint(first, second):
            key = (min(first, second), max(first, second))
            if key in midpoint_cache:
                return midpoint_cache[key]
            a = vertices[first]
            b = vertices[second]
            midpoint_value = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0, (a[2] + b[2]) / 2.0)
            length = math.sqrt(sum(component * component for component in midpoint_value))
            index = len(vertices)
            vertices.append(tuple(component / length * radius for component in midpoint_value))
            midpoint_cache[key] = index
            return index

        new_faces = []
        for a, b, c in faces:
            ab = midpoint(a, b)
            bc = midpoint(b, c)
            ca = midpoint(c, a)
            new_faces.extend([(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)])
        faces = new_faces
    return vertices, faces


def cone(radius1=1.0, radius2=0.0, depth=2.0, vertices=32):
    radius1 = _positive(radius1, "radius1")
    if isinstance(radius2, bool) or not isinstance(radius2, (int, float)):
        raise ValueError("radius2 must be a finite number.")
    radius2 = float(radius2)
    if not math.isfinite(radius2) or not 0.0 <= radius2 <= 1000.0:
        raise ValueError("radius2 must be between 0 and 1000.")
    depth = _positive(depth, "depth")
    vertices = _segments(vertices, "vertices", 3, MAX_SEGMENTS)
    half = depth / 2.0
    points = []
    for index in range(vertices):
        angle = 2.0 * math.pi * index / vertices
        points.append((math.cos(angle), math.sin(angle)))

    mesh_vertices = [(x * radius1, y * radius1, -half) for x, y in points]
    faces = []
    if radius2 == 0.0:
        apex_index = len(mesh_vertices)
        mesh_vertices.append((0.0, 0.0, half))
        for index in range(vertices):
            next_index = (index + 1) % vertices
            faces.append((index, next_index, apex_index))
    else:
        top_start = len(mesh_vertices)
        mesh_vertices.extend((x * radius2, y * radius2, half) for x, y in points)
        for index in range(vertices):
            next_index = (index + 1) % vertices
            faces.append((index, next_index, top_start + next_index, top_start + index))
        faces.append(tuple(top_start + index for index in range(vertices)))

    faces.append(tuple(reversed(range(vertices))))
    return mesh_vertices, faces


def cylinder(radius=1.0, depth=2.0, vertices=32):
    return cone(radius1=radius, radius2=radius, depth=depth, vertices=vertices)


def torus(major_radius=1.0, minor_radius=0.25, major_segments=48, minor_segments=12):
    major_radius = _positive(major_radius, "major_radius")
    minor_radius = _positive(minor_radius, "minor_radius")
    if minor_radius >= major_radius:
        raise ValueError("minor_radius must be smaller than major_radius.")
    major_segments = _segments(major_segments, "major_segments", 3, MAX_SEGMENTS)
    minor_segments = _segments(minor_segments, "minor_segments", 3, 64)
    vertices = []
    for major_index in range(major_segments):
        major_angle = 2.0 * math.pi * major_index / major_segments
        center_x = major_radius * math.cos(major_angle)
        center_y = major_radius * math.sin(major_angle)
        for minor_index in range(minor_segments):
            minor_angle = 2.0 * math.pi * minor_index / minor_segments
            ring_radius = major_radius + minor_radius * math.cos(minor_angle)
            vertices.append((
                ring_radius * math.cos(major_angle),
                ring_radius * math.sin(major_angle),
                minor_radius * math.sin(minor_angle),
            ))
    faces = []
    for major_index in range(major_segments):
        next_major = (major_index + 1) % major_segments
        for minor_index in range(minor_segments):
            next_minor = (minor_index + 1) % minor_segments
            a = major_index * minor_segments + minor_index
            b = next_major * minor_segments + minor_index
            c = next_major * minor_segments + next_minor
            d = major_index * minor_segments + next_minor
            faces.append((a, b, c, d))
    return vertices, faces


GENERATORS = {
    "plane": plane,
    "cube": cube,
    "uv_sphere": uv_sphere,
    "ico_sphere": ico_sphere,
    "cylinder": cylinder,
    "cone": cone,
    "torus": torus,
}
