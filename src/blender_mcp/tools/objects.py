"""Scene object and collection operations."""

from blender_mcp.bridge import request
from blender_mcp.tools._annotations import CREATE, DESTRUCTIVE, MUTATE, READ_ONLY


def register_object_tools(mcp):
    @mcp.tool(annotations=READ_ONLY)
    def list_scene_objects() -> list[dict]:
        """List objects in the active Blender scene with their type and transform."""
        return request("list_objects")

    @mcp.tool(annotations=CREATE)
    def create_cube(name: str = "MCP Cube", size: float = 2.0, location: list[float] | None = None) -> dict:
        """Create a cube mesh in the active scene. Size must be between 0.01 and 1000 Blender units."""
        return request("create_cube", {"name": name, "size": size, "location": location or [0, 0, 0]})

    @mcp.tool(annotations=MUTATE)
    def move_object(name: str, location: list[float]) -> dict:
        """Move a named scene object to an XYZ location, in Blender units."""
        return request("move_object", {"name": name, "location": location})

    @mcp.tool(annotations=READ_ONLY)
    def get_object_details(name: str) -> dict:
        """Get detailed transforms, hierarchy, collections, materials, modifiers, and type-specific data."""
        return request("object_details", {"name": name})

    @mcp.tool(annotations=MUTATE)
    def set_object_transform(
        name: str,
        location: list[float] | None = None,
        rotation_euler: list[float] | None = None,
        scale: list[float] | None = None,
        rotation_mode: str | None = None,
    ) -> dict:
        """Update one or more location, Euler rotation, scale, or rotation-mode values for an object."""
        return request("set_object_transform", {
            "name": name,
            "location": location,
            "rotation_euler": rotation_euler,
            "scale": scale,
            "rotation_mode": rotation_mode,
        })

    @mcp.tool(annotations=MUTATE)
    def rename_object(name: str, new_name: str) -> dict:
        """Rename an object in the active scene."""
        return request("rename_object", {"name": name, "new_name": new_name})

    @mcp.tool(annotations=DESTRUCTIVE)
    def delete_object(name: str) -> dict:
        """Delete an object and unlink it from all scenes and collections."""
        return request("delete_object", {"name": name})

    @mcp.tool(annotations=CREATE)
    def duplicate_object(
        name: str,
        new_name: str | None = None,
        linked: bool = False,
        location: list[float] | None = None,
    ) -> dict:
        """Duplicate an object, optionally sharing mesh data or placing the copy at a new location."""
        return request("duplicate_object", {
            "name": name,
            "new_name": new_name,
            "linked": linked,
            "location": location,
        })

    @mcp.tool(annotations=MUTATE)
    def set_object_visibility(
        name: str,
        hide_viewport: bool | None = None,
        hide_render: bool | None = None,
        hide_select: bool | None = None,
    ) -> dict:
        """Update viewport, render, or selection visibility for an object."""
        return request("set_object_visibility", {
            "name": name,
            "hide_viewport": hide_viewport,
            "hide_render": hide_render,
            "hide_select": hide_select,
        })

    @mcp.tool(annotations=MUTATE)
    def set_object_parent(name: str, parent_name: str | None = None, keep_transform: bool = True) -> dict:
        """Set or clear an object's parent, preserving its world transform by default."""
        return request("set_object_parent", {
            "name": name,
            "parent_name": parent_name,
            "keep_transform": keep_transform,
        })

    @mcp.tool(annotations=READ_ONLY)
    def list_collections() -> dict:
        """List scene and data-block collections with their objects and children."""
        return request("list_collections")

    @mcp.tool(annotations=CREATE)
    def create_collection(name: str, parent_name: str | None = None, scene_name: str | None = None) -> dict:
        """Create a collection in the scene or under an existing collection."""
        return request("create_collection", {"name": name, "parent_name": parent_name, "scene_name": scene_name})

    @mcp.tool(annotations=DESTRUCTIVE)
    def delete_collection(name: str) -> dict:
        """Remove a collection and unlink it from its parent/scenes without deleting its objects."""
        return request("delete_collection", {"name": name})

    @mcp.tool(annotations=MUTATE)
    def move_object_to_collection(object_name: str, collection_name: str) -> dict:
        """Link an existing object into a collection."""
        return request("move_object_to_collection", {
            "object_name": object_name,
            "collection_name": collection_name,
        })

    @mcp.tool(annotations=MUTATE)
    def unlink_object_from_collection(object_name: str, collection_name: str) -> dict:
        """Unlink an object from a collection without deleting the object."""
        return request("unlink_object_from_collection", {
            "object_name": object_name,
            "collection_name": collection_name,
        })

    @mcp.tool(annotations=MUTATE)
    def select_objects(names: list[str], active_name: str | None = None, deselect_others: bool = True) -> dict:
        """Select named objects in the active scene and optionally set the active object."""
        return request("select_objects", {
            "names": names,
            "active_name": active_name,
            "deselect_others": deselect_others,
        })

    @mcp.tool(annotations=READ_ONLY)
    def get_selected_objects() -> dict:
        """Return the currently selected objects and the active object."""
        return request("get_selected_objects")