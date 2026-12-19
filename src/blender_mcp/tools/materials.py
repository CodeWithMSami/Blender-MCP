"""Material creation, property, node graph, and assignment tools."""

from blender_mcp.bridge import request
from blender_mcp.tools._annotations import CREATE, DESTRUCTIVE, MUTATE, READ_ONLY


def register_material_tools(mcp):
    @mcp.tool(annotations=READ_ONLY)
    def list_materials() -> dict:
        """List materials with Principled BSDF properties and node counts."""
        return request("list_materials")

    @mcp.tool(annotations=CREATE)
    def create_material(
        name: str,
        base_color: list[float] | None = None,
        metallic: float = 0.0,
        roughness: float = 0.5,
        alpha: float = 1.0,
    ) -> dict:
        """Create a node-based material with a configured Principled BSDF."""
        return request("create_material", {
            "name": name,
            "base_color": base_color or [0.8, 0.8, 0.8, 1.0],
            "metallic": metallic,
            "roughness": roughness,
            "alpha": alpha,
        })

    @mcp.tool(annotations=MUTATE)
    def update_material(
        material_name: str,
        base_color: list[float] | None = None,
        metallic: float | None = None,
        roughness: float | None = None,
        alpha: float | None = None,
        specular: float | None = None,
        ior: float | None = None,
        emission_color: list[float] | None = None,
        emission_strength: float | None = None,
        transmission: float | None = None,
    ) -> dict:
        """Update one or more Principled BSDF material properties across Blender versions."""
        return request("update_material", {
            "material_name": material_name,
            "base_color": base_color,
            "metallic": metallic,
            "roughness": roughness,
            "alpha": alpha,
            "specular": specular,
            "ior": ior,
            "emission_color": emission_color,
            "emission_strength": emission_strength,
            "transmission": transmission,
        })

    @mcp.tool(annotations=DESTRUCTIVE)
    def delete_material(material_name: str) -> dict:
        """Delete a material and unlink it from users."""
        return request("delete_material", {"material_name": material_name})

    @mcp.tool(annotations=MUTATE)
    def assign_material(object_name: str, material_name: str, face_indices: list[int] | None = None) -> dict:
        """Assign a material to an object or to selected mesh faces."""
        return request("assign_material", {
            "object_name": object_name,
            "material_name": material_name,
            "face_indices": face_indices,
        })

    @mcp.tool(annotations=READ_ONLY)
    def list_material_nodes(material_name: str) -> dict:
        """List a material's shader nodes, input values, sockets, and links."""
        return request("list_material_nodes", {"material_name": material_name})

    @mcp.tool(annotations=CREATE)
    def add_material_node(
        material_name: str,
        node_type: str,
        name: str | None = None,
        location: list[float] | None = None,
    ) -> dict:
        """Add a shader node by Blender node type id, such as ShaderNodeTexNoise."""
        return request("add_material_node", {
            "material_name": material_name,
            "node_type": node_type,
            "name": name,
            "location": location or [0, 0],
        })

    @mcp.tool(annotations=MUTATE)
    def set_material_node_input(
        material_name: str,
        node_name: str,
        input_name: str,
        value: float | int | bool | str | list[float],
    ) -> dict:
        """Set a shader node input's JSON-compatible default value."""
        return request("set_material_node_input", {
            "material_name": material_name,
            "node_name": node_name,
            "input_name": input_name,
            "value": value,
        })

    @mcp.tool(annotations=MUTATE)
    def connect_material_nodes(
        material_name: str,
        from_node: str,
        from_output: str,
        to_node: str,
        to_input: str,
    ) -> dict:
        """Connect a shader node output socket to another node's input socket."""
        return request("connect_material_nodes", {
            "material_name": material_name,
            "from_node": from_node,
            "from_output": from_output,
            "to_node": to_node,
            "to_input": to_input,
        })

    @mcp.tool(annotations=DESTRUCTIVE)
    def remove_material_node(material_name: str, node_name: str) -> dict:
        """Remove a node and its links from a material node tree."""
        return request("remove_material_node", {"material_name": material_name, "node_name": node_name})