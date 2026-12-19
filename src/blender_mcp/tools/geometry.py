"""Primitive mesh creation, geometry inspection, and mesh editing tools."""

from blender_mcp.bridge import request
from blender_mcp.tools._annotations import CREATE, DESTRUCTIVE, DESTRUCTIVE_NONIDEMPOTENT, MUTATE, READ_ONLY


def register_geometry_tools(mcp):
    @mcp.tool(annotations=CREATE)
    def create_primitive(
        primitive_type: str,
        name: str | None = None,
        location: list[float] | None = None,
        rotation_euler: list[float] | None = None,
        scale: list[float] | None = None,
        parameters: dict | None = None,
    ) -> dict:
        """Create a mesh primitive: plane, cube, uv_sphere, ico_sphere, cylinder, cone, or torus.

        Type-specific parameters: plane(size_x,size_y); cube(size); uv_sphere(radius,segments,rings);
        ico_sphere(radius,subdivisions); cylinder(radius,depth,vertices); cone(radius1,radius2,depth,vertices);
        torus(major_radius,minor_radius,major_segments,minor_segments).
        """
        return request("create_primitive", {
            "primitive_type": primitive_type,
            "name": name,
            "location": location or [0, 0, 0],
            "rotation_euler": rotation_euler or [0, 0, 0],
            "scale": scale or [1, 1, 1],
            "parameters": parameters or {},
        })

    @mcp.tool(annotations=READ_ONLY)
    def get_mesh_info(name: str, include_geometry: bool = False) -> dict:
        """Inspect mesh counts, materials, modifiers, and optionally bounded vertex/polygon data."""
        return request("mesh_info", {"name": name, "include_geometry": include_geometry})

    @mcp.tool(annotations=MUTATE)
    def set_mesh_vertex(name: str, vertex_index: int, location: list[float]) -> dict:
        """Set the XYZ location of one mesh vertex."""
        return request("set_mesh_vertex", {
            "name": name,
            "vertex_index": vertex_index,
            "location": location,
        })

    @mcp.tool(annotations=CREATE)
    def add_mesh_geometry(name: str, vertices: list[list[float]], faces: list[list[int]]) -> dict:
        """Append vertices and faces to an existing mesh; face indices refer to the new vertices."""
        return request("add_mesh_geometry", {"name": name, "vertices": vertices, "faces": faces})

    @mcp.tool(annotations=CREATE)
    def add_mesh_edges(name: str, edges: list[list[int]]) -> dict:
        """Add edges between existing mesh vertices; each edge is a pair of distinct vertex indices."""
        return request("add_mesh_edges", {"name": name, "edges": edges})

    @mcp.tool(annotations=DESTRUCTIVE)
    def delete_mesh_edges(name: str, edge_indices: list[int]) -> dict:
        """Delete mesh edges by index along with any attached faces."""
        return request("delete_mesh_edges", {"name": name, "edge_indices": edge_indices})

    @mcp.tool(annotations=DESTRUCTIVE)
    def delete_mesh_faces(name: str, face_indices: list[int]) -> dict:
        """Delete selected polygon faces from a mesh by index."""
        return request("delete_mesh_faces", {"name": name, "face_indices": face_indices})

    @mcp.tool(annotations=DESTRUCTIVE)
    def delete_mesh_vertices(name: str, vertex_indices: list[int]) -> dict:
        """Delete selected vertices and attached edges/faces from a mesh by index."""
        return request("delete_mesh_vertices", {"name": name, "vertex_indices": vertex_indices})

    @mcp.tool(annotations=DESTRUCTIVE_NONIDEMPOTENT)
    def mesh_operation(name: str, operation: str, parameters: dict | None = None) -> dict:
        """Run a common mesh operation: subdivide, triangulate, recalculate_normals, remove_doubles,
        bevel, or extrude_faces. Parameters are operation-specific and validated in Blender."""
        return request("mesh_operation", {
            "name": name,
            "operation": operation,
            "parameters": parameters or {},
        })

    @mcp.tool(annotations=MUTATE)
    def set_object_mode(name: str, mode: str) -> dict:
        """Switch an object into EDIT or OBJECT mode in interactive Blender."""
        return request("set_object_mode", {"name": name, "mode": mode})