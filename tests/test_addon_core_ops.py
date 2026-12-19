"""Tests for dispatcher, system, scene, object, geometry, and Python add-on operations."""

import unittest
from unittest.mock import patch

from addon_test_utils import reset_addon_environment, state

from blender_mcp_bridge import operations
from blender_mcp_bridge import settings as addon_settings


def run(method, params=None):
    return operations.handle_request(method, params or {})


class DispatcherTests(unittest.TestCase):
    def setUp(self):
        reset_addon_environment()

    def test_invalid_dispatch_arguments_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "non-empty string"):
            operations.handle_request("", {})
        with self.assertRaisesRegex(ValueError, "non-empty string"):
            operations.handle_request(None, {})
        with self.assertRaisesRegex(ValueError, "JSON object"):
            operations.handle_request("scene_summary", [])
        with self.assertRaisesRegex(ValueError, "Unsupported bridge method"):
            operations.handle_request("does_not_exist", {})

    def test_all_handlers_are_callable(self):
        self.assertGreaterEqual(len(operations._HANDLERS), 70)
        for name, handler in operations._HANDLERS.items():
            self.assertTrue(callable(handler), name)

    def test_blender_info_reports_runtime_and_compatibility(self):
        reset_addon_environment(version=(3, 6, 0))
        info = run("blender_info")
        self.assertEqual(info["blender_version"], "3.6.0")
        self.assertEqual(info["blender_version_tuple"], [3, 6, 0])
        self.assertFalse(info["compatibility"]["eevee_next"])
        self.assertEqual(info["compatibility"]["python_api"], "3.9+")
        self.assertEqual(info["addon_version"], operations.ops_system.ADDON_VERSION)

        reset_addon_environment(version=(4, 2, 0))
        info = run("blender_info")
        self.assertEqual(info["blender_version"], "4.2.0")
        self.assertTrue(info["compatibility"]["eevee_next"])

    def test_engine_name_resolves_by_blender_version(self):
        from blender_mcp_bridge import compat

        reset_addon_environment(version=(3, 6, 0))
        self.assertEqual(compat.resolve_engine_name("EEVEE"), "BLENDER_EEVEE")
        self.assertEqual(compat.resolve_engine_name("BLENDER_EEVEE_NEXT"), "BLENDER_EEVEE")
        self.assertEqual(compat.resolve_engine_name("CYCLES"), "CYCLES")
        reset_addon_environment(version=(4, 2, 0))
        self.assertEqual(compat.resolve_engine_name("EEVEE"), "BLENDER_EEVEE_NEXT")
        self.assertEqual(compat.resolve_engine_name("BLENDER_EEVEE"), "BLENDER_EEVEE_NEXT")
        self.assertEqual(compat.resolve_engine_name("BLENDER_EEVEE_NEXT"), "BLENDER_EEVEE_NEXT")


class SceneAndObjectTests(unittest.TestCase):
    def setUp(self):
        reset_addon_environment()

    def test_scene_inspection_reports_initial_state(self):
        summary = run("scene_summary")
        self.assertEqual(summary["scene"], "Scene")
        self.assertEqual(summary["object_count"], 1)
        self.assertEqual(summary["render_resolution"], [1920, 1080])

        scenes = run("list_scenes")
        self.assertEqual(scenes["active_scene"], "Scene")
        self.assertEqual(scenes["scenes"][0]["camera"], "Camera")
        self.assertTrue(scenes["scenes"][0]["is_active"])

        details = run("scene_details")
        self.assertEqual(details["object_counts_by_type"], {"CAMERA": 1})
        self.assertEqual(details["world"], "World")
        self.assertEqual(details["render"]["engine"], "BLENDER_EEVEE")

        inventory = run("scene_inventory")
        self.assertEqual(inventory["scenes"], ["Scene"])
        self.assertIn("World", inventory["worlds"])
        with self.assertRaisesRegex(ValueError, "No scene named"):
            run("scene_details", {"scene_name": "Missing"})

    def test_cube_create_move_transform_rename_and_delete(self):
        created = run("create_cube", {"name": "Crate", "size": 4.0, "location": [1, 2, 3]})
        self.assertEqual(created, {"name": "Crate", "type": "MESH", "location": [1.0, 2.0, 3.0]})
        self.assertEqual(run("object_details", {"name": "Crate"})["dimensions"], [4.0, 4.0, 4.0])

        moved = run("move_object", {"name": "Crate", "location": [2, 0, -1]})
        self.assertEqual(moved["location"], [2.0, 0.0, -1.0])

        transformed = run(
            "set_object_transform",
            {
                "name": "Crate",
                "location": [0, 0, 0],
                "rotation_euler": [0, 0, 1.5],
                "scale": [2, 3, 4],
                "rotation_mode": "ZYX",
            },
        )
        self.assertEqual(transformed["changed"], ["location", "rotation_euler", "rotation_mode", "scale"])
        self.assertEqual(transformed["transform"]["rotation_mode"], "ZYX")

        renamed = run("rename_object", {"name": "Crate", "new_name": "Crate2"})
        self.assertEqual(renamed["old_name"], "Crate")
        self.assertEqual(renamed["new_name"], "Crate2")
        removed = run("delete_object", {"name": "Crate2"})
        self.assertEqual(removed, {"removed": "Crate2", "type": "MESH"})
        with self.assertRaisesRegex(ValueError, "No object named"):
            run("object_details", {"name": "Crate2"})

    def test_object_validation_errors(self):
        run("create_cube", {"name": "Cube"})
        cases = [
            ("create_cube", {"name": "Bad", "size": 0}, "at least 0.01"),
            ("set_object_transform", {"name": "Cube"}, "Provide at least one"),
            ("set_object_transform", {"name": "Cube", "scale": [1, 0, 1]}, "non-zero"),
            ("set_object_transform", {"name": "Cube", "rotation_mode": "BAD"}, "rotation_mode"),
            ("rename_object", {"name": "Cube", "new_name": "Camera"}, "already exists"),
            ("object_details", {"name": "Missing"}, "No object named"),
            ("move_object", {"name": "Cube", "location": [1, 2]}, "exactly 3 numbers"),
        ]
        for method, params, expected in cases:
            with self.subTest(method=method, params=params):
                with self.assertRaisesRegex(ValueError, expected):
                    run(method, params)

    def test_duplicate_object_copies_or_links_data_and_supports_rollback(self):
        run("create_cube", {"name": "Cube"})
        copied = run("duplicate_object", {"name": "Cube", "new_name": "Copy", "location": [4, 0, 0]})
        self.assertFalse(copied["linked_data"])
        self.assertEqual(copied["duplicate"], "Copy")
        self.assertEqual(copied["object"]["location"], [4.0, 0.0, 0.0])
        self.assertIsNot(
            state.data.objects.get("Cube").data,
            state.data.objects.get("Copy").data,
        )

        linked = run("duplicate_object", {"name": "Cube", "new_name": "Linked", "linked": True})
        self.assertTrue(linked["linked_data"])
        self.assertIs(
            state.data.objects.get("Cube").data,
            state.data.objects.get("Linked").data,
        )

        with self.assertRaisesRegex(ValueError, "already exists"):
            run("duplicate_object", {"name": "Cube", "new_name": "Copy"})

        scene = state.context.scene
        with patch.object(scene.collection.objects, "link", side_effect=RuntimeError("link failed")):
            with self.assertRaisesRegex(RuntimeError, "link failed"):
                run("duplicate_object", {"name": "Cube", "new_name": "Failed"})
        self.assertIsNone(state.data.objects.get("Failed"))

    def test_visibility_and_parenting_validation(self):
        run("create_cube", {"name": "Child"})
        run("create_cube", {"name": "Parent"})
        changed = run(
            "set_object_visibility",
            {"name": "Child", "hide_viewport": True, "hide_render": True, "hide_select": True},
        )
        self.assertEqual(changed["changed"], ["hide_viewport", "hide_render", "hide_select"])
        self.assertTrue(changed["visibility"]["hide_render"])
        with self.assertRaisesRegex(ValueError, "Provide at least one"):
            run("set_object_visibility", {"name": "Child"})

        parented = run("set_object_parent", {"name": "Child", "parent_name": "Parent"})
        self.assertEqual(parented, {"object": "Child", "parent": "Parent"})
        state.data.objects.get("Parent").parent = state.data.objects.get("Child")
        with self.assertRaisesRegex(ValueError, "cycle"):
            run("set_object_parent", {"name": "Parent", "parent_name": "Child"})
        with self.assertRaisesRegex(ValueError, "itself"):
            run("set_object_parent", {"name": "Parent", "parent_name": "Parent"})
        cleared = run("set_object_parent", {"name": "Parent", "parent_name": None})
        self.assertEqual(cleared, {"object": "Parent", "parent": None})

    def test_collections_support_create_move_unlink_and_delete(self):
        run("create_cube", {"name": "Cube"})
        created = run("create_collection", {"name": "Props"})
        self.assertEqual(created, {"name": "Props", "parent": "Scene Collection"})
        with self.assertRaisesRegex(ValueError, "already exists"):
            run("create_collection", {"name": "Props"})
        with self.assertRaisesRegex(ValueError, "master collection"):
            run("delete_collection", {"name": "Scene Collection"})

        child = run("create_collection", {"name": "SubProps", "parent_name": "Props"})
        self.assertEqual(child["parent"], "Props")

        linked = run("move_object_to_collection", {"object_name": "Cube", "collection_name": "Props"})
        self.assertTrue(linked["newly_linked"])
        self.assertEqual(linked["collections"], ["Props", "Scene Collection"])
        again = run("move_object_to_collection", {"object_name": "Cube", "collection_name": "Props"})
        self.assertFalse(again["newly_linked"])

        unlinked = run("unlink_object_from_collection", {"object_name": "Cube", "collection_name": "Props"})
        self.assertEqual(unlinked["collections"], ["Scene Collection"])
        with self.assertRaisesRegex(ValueError, "not linked"):
            run("unlink_object_from_collection", {"object_name": "Cube", "collection_name": "Props"})
        with self.assertRaisesRegex(ValueError, "No collection named"):
            run("move_object_to_collection", {"object_name": "Cube", "collection_name": "Missing"})

        listing = run("list_collections")
        names = [collection["name"] for collection in listing["collections"]]
        self.assertEqual(names[0], "Scene Collection")
        self.assertIn("Props", names)

        deleted = run("delete_collection", {"name": "Props"})
        self.assertEqual(deleted["removed"], "Props")
        self.assertIsNone(state.data.collections.get("Props"))

    def test_selection_operations(self):
        run("create_cube", {"name": "A"})
        run("create_cube", {"name": "B"})
        selected = run("select_objects", {"names": ["A", "B"], "active_name": "A"})
        self.assertEqual(selected["selected"], ["A", "B"])
        self.assertEqual(selected["active"], "A")
        current = run("get_selected_objects")
        self.assertEqual([item["name"] for item in current["selected"]], ["A", "B"])
        self.assertEqual(current["active"], "A")

        selected = run("select_objects", {"names": ["B"], "deselect_others": False})
        self.assertEqual(selected["selected"], ["B"])
        current = run("get_selected_objects")
        self.assertEqual(sorted(item["name"] for item in current["selected"]), ["A", "B"])
        self.assertEqual(current["active"], "B")
        with self.assertRaisesRegex(ValueError, "list of at most 200"):
            run("select_objects", {"names": "A"})


class GeometryTests(unittest.TestCase):
    def setUp(self):
        reset_addon_environment()

    def test_create_all_primitives_with_expected_topology(self):
        expectations = [
            ("plane", {"size_x": 4, "size_y": 2}, 4, 1),
            ("cube", {"size": 2}, 8, 6),
            ("uv_sphere", {"segments": 8, "rings": 4}, 26, 32),
            ("ico_sphere", {"subdivisions": 2}, 42, 80),
            ("cylinder", {"vertices": 8}, 16, 10),
            ("cone", {"vertices": 8}, 9, 9),
            ("torus", {"major_segments": 8, "minor_segments": 4}, 32, 32),
        ]
        for primitive_type, parameters, vertices, polygons in expectations:
            with self.subTest(primitive_type=primitive_type):
                result = run(
                    "create_primitive",
                    {
                        "primitive_type": primitive_type,
                        "name": "Primitive " + primitive_type,
                        "location": [1, 2, 3],
                        "scale": [2, 2, 2],
                        "parameters": parameters,
                    },
                )
                self.assertEqual(result["mesh"]["vertices"], vertices)
                self.assertEqual(result["mesh"]["polygons"], polygons)
                self.assertEqual(result["object"]["location"], [1.0, 2.0, 3.0])
                self.assertEqual(result["object"]["scale"], [2.0, 2.0, 2.0])

        default_named = run("create_primitive", {"primitive_type": "cube"})
        self.assertEqual(default_named["object"]["name"], "MCP Cube")

    def test_create_primitive_validation(self):
        cases = [
            ({"primitive_type": "teapot"}, "primitive_type must be one of"),
            ({"primitive_type": "cube", "parameters": {"radius": 2}}, "Unsupported parameters"),
            ({"primitive_type": "uv_sphere", "parameters": {"segments": 2}}, "between 3"),
            ({"primitive_type": "ico_sphere", "parameters": {"subdivisions": True}}, "integer"),
            ({"primitive_type": "torus", "parameters": {"minor_radius": 2}}, "minor_radius"),
            ({"primitive_type": "cube", "scale": [0, 1, 1]}, "at least 0.0001"),
        ]
        for params, expected in cases:
            with self.subTest(params=params):
                with self.assertRaisesRegex(ValueError, expected):
                    run("create_primitive", params)

    def test_mesh_info_and_vertex_editing(self):
        run("create_primitive", {"primitive_type": "cube", "name": "Cube"})
        info = run("mesh_info", {"name": "Cube", "include_geometry": True})
        self.assertEqual(info["mesh"]["vertices"], 8)
        self.assertEqual(len(info["geometry"]["vertices"]), 8)
        self.assertFalse(info["geometry"]["truncated"])
        self.assertTrue(run("mesh_info", {"name": "Cube"})["object"]["name"] == "Cube")
        self.assertNotIn("geometry", run("mesh_info", {"name": "Cube"}))

        updated = run("set_mesh_vertex", {"name": "Cube", "vertex_index": 0, "location": [9, 8, 7]})
        self.assertEqual(updated["location"], [9.0, 8.0, 7.0])
        with self.assertRaisesRegex(ValueError, "at most 7"):
            run("set_mesh_vertex", {"name": "Cube", "vertex_index": 8, "location": [0, 0, 0]})
        with self.assertRaisesRegex(ValueError, "not a mesh object"):
            run("mesh_info", {"name": "Camera"})

    def test_add_and_delete_mesh_geometry(self):
        run("create_primitive", {"primitive_type": "cube", "name": "Cube"})
        added = run(
            "add_mesh_geometry",
            {
                "name": "Cube",
                "vertices": [[5, 5, 5], [6, 5, 5], [5, 6, 5]],
                "faces": [[0, 1, 2]],
            },
        )
        self.assertEqual(added["mesh"]["vertices"], 11)
        self.assertEqual(added["mesh"]["polygons"], 7)

        with self.assertRaisesRegex(ValueError, "duplicate vertex index"):
            run(
                "add_mesh_geometry",
                {"name": "Cube", "vertices": [[9, 9, 9], [9, 9, 8], [9, 8, 9]], "faces": [[0, 1, 1]]},
            )
        with self.assertRaisesRegex(ValueError, "Could not add face"):
            run(
                "add_mesh_geometry",
                {
                    "name": "Cube",
                    "vertices": [[10, 10, 10], [11, 10, 10], [10, 11, 10]],
                    "faces": [[0, 1, 2], [0, 1, 2]],
                },
            )
        self.assertEqual(run("mesh_info", {"name": "Cube"})["mesh"]["vertices"], 11)

        run("create_primitive", {"primitive_type": "plane", "name": "Plane"})
        edge_added = run("add_mesh_edges", {"name": "Plane", "edges": [[0, 2]]})
        self.assertEqual(edge_added["added_edges"], 1)
        self.assertEqual(edge_added["mesh"]["edges"], 5)
        with self.assertRaisesRegex(ValueError, "already exists"):
            run("add_mesh_edges", {"name": "Plane", "edges": [[0, 1]]})
        with self.assertRaisesRegex(ValueError, "different vertices"):
            run("add_mesh_edges", {"name": "Plane", "edges": [[0, 0]]})
        with self.assertRaisesRegex(ValueError, "non-empty list"):
            run("add_mesh_edges", {"name": "Plane", "edges": []})

        # Deleting the added diagonal edge leaves the original plane face intact.
        removed_edge = run("delete_mesh_edges", {"name": "Plane", "edge_indices": [4, 4]})
        self.assertEqual(removed_edge["removed_edges"], 1)
        self.assertEqual(removed_edge["mesh"]["edges"], 4)
        self.assertEqual(removed_edge["mesh"]["polygons"], 1)

        run("create_primitive", {"primitive_type": "plane", "name": "FaceDelete"})
        removed_face = run("delete_mesh_faces", {"name": "FaceDelete", "face_indices": [0]})
        self.assertEqual(removed_face["removed_faces"], 1)
        self.assertEqual(removed_face["mesh"]["polygons"], 0)

        run("create_primitive", {"primitive_type": "plane", "name": "VertexDelete"})
        removed_vertex = run("delete_mesh_vertices", {"name": "VertexDelete", "vertex_indices": [0]})
        self.assertEqual(removed_vertex["removed_vertices"], 1)
        self.assertEqual(removed_vertex["mesh"]["vertices"], 3)
        with self.assertRaisesRegex(ValueError, "non-empty list"):
            run("delete_mesh_vertices", {"name": "VertexDelete", "vertex_indices": []})
        with self.assertRaisesRegex(ValueError, "non-empty list"):
            run("delete_mesh_faces", {"name": "Plane", "face_indices": []})
        with self.assertRaisesRegex(ValueError, "non-empty list"):
            run("delete_mesh_edges", {"name": "Plane", "edge_indices": []})

    def test_mesh_operations_and_validation(self):
        def make(name):
            run("create_primitive", {"primitive_type": "cube", "name": name})
            return name

        sub = run("mesh_operation", {"name": make("Sub"), "operation": "subdivide", "parameters": {"cuts": 1}})
        self.assertEqual(sub["mesh"]["polygons"], 24)
        tri = run("mesh_operation", {"name": make("Tri"), "operation": "triangulate"})
        self.assertEqual(tri["mesh"]["polygons"], 12)
        run("mesh_operation", {"name": make("Normals"), "operation": "recalculate_normals"})
        run("mesh_operation", {"name": make("Merge"), "operation": "remove_doubles", "parameters": {"distance": 0.0001}})
        bevel = run("mesh_operation", {"name": make("Bevel"), "operation": "bevel", "parameters": {"offset": 0.05, "segments": 2}})
        self.assertEqual(bevel["operation"], "bevel")
        extrude = run(
            "mesh_operation",
            {"name": make("Extrude"), "operation": "extrude_faces", "parameters": {"face_indices": [0], "translation": [0, 0, 1]}},
        )
        self.assertEqual(extrude["mesh"]["vertices"], 12)
        self.assertEqual(extrude["mesh"]["polygons"], 11)
        extrude_all = run("mesh_operation", {"name": make("ExtrudeAll"), "operation": "extrude_faces"})
        self.assertEqual(extrude_all["mesh"]["polygons"], 36)

        run("create_primitive", {"primitive_type": "plane", "name": "NoFaces"})
        run("delete_mesh_faces", {"name": "NoFaces", "face_indices": [0]})
        with self.assertRaisesRegex(ValueError, "operation must be one of"):
            run("mesh_operation", {"name": "Sub", "operation": "explode"})
        with self.assertRaisesRegex(ValueError, "Unsupported parameters"):
            run("mesh_operation", {"name": "Tri", "operation": "triangulate", "parameters": {"cuts": 2}})
        with self.assertRaisesRegex(ValueError, "at least 1"):
            run("mesh_operation", {"name": "Tri", "operation": "subdivide", "parameters": {"cuts": 0}})
        with self.assertRaisesRegex(ValueError, "at most 5"):
            run("mesh_operation", {"name": make("ExtrudeError"), "operation": "extrude_faces", "parameters": {"face_indices": [999]}})
        with self.assertRaisesRegex(ValueError, "No faces"):
            run("mesh_operation", {"name": "NoFaces", "operation": "extrude_faces"})

    def test_object_mode_switching(self):
        run("create_primitive", {"primitive_type": "cube", "name": "Cube"})
        edit = run("set_object_mode", {"name": "Cube", "mode": "edit"})
        self.assertEqual(edit["mode"], "EDIT")
        self.assertEqual(edit["active"], "Cube")
        obj = run("set_object_mode", {"name": "Cube", "mode": "OBJECT"})
        self.assertEqual(obj["mode"], "OBJECT")
        with self.assertRaisesRegex(ValueError, "OBJECT or EDIT"):
            run("set_object_mode", {"name": "Cube", "mode": "POSE"})


class PythonExecutionTests(unittest.TestCase):
    def setUp(self):
        reset_addon_environment()
        addon_settings.SETTINGS["allow_python_execution"] = True

    def test_python_execution_requires_setting_and_confirmation(self):
        addon_settings.SETTINGS["allow_python_execution"] = False
        with self.assertRaisesRegex(PermissionError, "disabled"):
            run("execute_python", {"code": "result = 1", "confirm_unsandboxed": True})
        addon_settings.SETTINGS["allow_python_execution"] = True
        with self.assertRaisesRegex(PermissionError, "confirm_unsandboxed=true"):
            run("execute_python", {"code": "result = 1"})
        with self.assertRaisesRegex(PermissionError, "confirm_unsandboxed=true"):
            run("execute_python", {"code": "result = 1", "confirm_unsandboxed": False})

    def test_python_execution_validates_code(self):
        cases = [
            ({"code": "", "confirm_unsandboxed": True}, "non-empty Python string"),
            ({"code": "   ", "confirm_unsandboxed": True}, "non-empty Python string"),
            ({"code": 123, "confirm_unsandboxed": True}, "non-empty Python string"),
            ({"code": "x = 1" * 20001, "confirm_unsandboxed": True}, "100000-byte limit"),
        ]
        for params, expected in cases:
            with self.subTest(expected=expected):
                with self.assertRaisesRegex(ValueError, expected):
                    run("execute_python", params)

    def test_python_execution_captures_output_and_result(self):
        result = run(
            "execute_python",
            {
                "code": "import sys\nprint('hello')\nprint('oops', file=sys.stderr)\nresult = {'value': 3, 'nan': float('nan')}",
                "confirm_unsandboxed": True,
            },
        )
        self.assertEqual(result["stdout"], "hello\n")
        self.assertEqual(result["stderr"], "oops\n")
        self.assertFalse(result["stdout_truncated"])
        self.assertFalse(result["stderr_truncated"])
        self.assertEqual(result["result"]["value"], 3)
        self.assertEqual(result["result"]["nan"], "nan")

    def test_python_execution_bounds_output_and_reports_errors(self):
        result = run(
            "execute_python",
            {"code": "print('x' * 100050)", "confirm_unsandboxed": True},
        )
        self.assertEqual(len(result["stdout"]), operations.MAX_CAPTURED_OUTPUT_CHARS)
        self.assertTrue(result["stdout_truncated"])

        with self.assertRaisesRegex(RuntimeError, "ValueError: boom"):
            run(
                "execute_python",
                {"code": "print('before')\nraise ValueError('boom')", "confirm_unsandboxed": True},
            )


if __name__ == "__main__":
    unittest.main()
