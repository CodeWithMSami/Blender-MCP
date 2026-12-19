"""Tests for MCP server registration, tool schemas, safety hints, and request forwarding."""

import unittest
from unittest.mock import patch

import blender_mcp
from blender_mcp import server
from blender_mcp.server import mcp


TOOLS = mcp._tool_manager._tools

READ_ONLY_TOOLS = {
    "get_scene_summary",
    "get_blender_info",
    "list_scenes",
    "get_scene_details",
    "get_scene_inventory",
    "list_scene_objects",
    "get_object_details",
    "list_collections",
    "get_selected_objects",
    "get_mesh_info",
    "list_materials",
    "list_material_nodes",
    "list_modifiers",
    "list_lights",
    "list_cameras",
    "get_world_settings",
    "list_animation",
    "get_scene_timeline",
    "get_render_settings",
    "get_file_info",
    "get_blender_job_status",
    "get_blendfile_summary_datablocks",
    "get_blendfile_diagnostics",
}

DESTRUCTIVE_TOOLS = {
    "delete_object",
    "delete_collection",
    "delete_mesh_edges",
    "delete_mesh_faces",
    "delete_mesh_vertices",
    "mesh_operation",
    "delete_material",
    "remove_material_node",
    "apply_modifier",
    "remove_modifier",
    "delete_keyframe",
    "clear_animation",
    "execute_blender_code",
    "execute_blender_code_for_cli",
    "start_blender_job",
    "render_viewport_to_path",
    "render_thumbnail_to_path",
    "capture_screenshot",
    "save_blend_file",
    "open_blend_file",
    "export_scene",
    "cancel_blender_job",
}

EXTERNAL_TOOLS = {
    "execute_blender_code",
    "execute_blender_code_for_cli",
    "start_blender_job",
    "render_viewport_to_path",
    "render_thumbnail_to_path",
    "capture_screenshot",
    "save_blend_file",
    "open_blend_file",
    "export_scene",
    "import_scene",
}


def call_tool(tool_name, **kwargs):
    """Invoke a registered tool wrapper directly with keyword arguments."""
    return TOOLS[tool_name].fn(**kwargs)


class ToolRegistrationTests(unittest.TestCase):
    def test_expected_tool_count_and_unique_nonempty_metadata(self):
        self.assertEqual(len(TOOLS), 81)
        self.assertEqual(len(set(TOOLS)), 81)
        for name, tool in TOOLS.items():
            with self.subTest(tool=name):
                self.assertEqual(tool.name, name)
                self.assertTrue(tool.description and len(tool.description) > 20)
                self.assertIsInstance(tool.parameters, dict)
                self.assertEqual(tool.parameters.get("type"), "object")
                self.assertIsNotNone(tool.annotations)

    def test_key_tools_and_required_parameters_are_exposed(self):
        expectations = {
            "move_object": {"name", "location"},
            "create_primitive": {"primitive_type"},
            "mesh_operation": {"name", "operation"},
            "assign_material": {"object_name", "material_name"},
            "add_modifier": {"object_name", "modifier_type"},
            "create_keyframe": {"name", "data_path", "frame", "value"},
            "set_scene_timeline": set(),
            "set_render_settings": set(),
            "capture_screenshot": {"output_path"},
            "open_blend_file": {"filepath"},
            "export_scene": {"filepath"},
            "execute_blender_code": {"code"},
            "start_blender_job": {"blend_file", "code"},
            "render_thumbnail_to_path": {"blend_file", "output_path"},
            "get_scene_details": set(),
        }
        for name, required in expectations.items():
            with self.subTest(tool=name):
                self.assertIn(name, TOOLS)
                schema = TOOLS[name].parameters
                self.assertEqual(set(schema.get("required", [])), required)
                self.assertTrue(set(schema["properties"]) >= required)

    def test_safety_annotations_cover_read_only_destructive_and_external_tools(self):
        for name in READ_ONLY_TOOLS:
            with self.subTest(tool=name):
                annotations = TOOLS[name].annotations
                self.assertTrue(annotations.read_only_hint)
                self.assertFalse(annotations.destructive_hint)
        for name in DESTRUCTIVE_TOOLS:
            with self.subTest(tool=name):
                annotations = TOOLS[name].annotations
                self.assertFalse(annotations.read_only_hint)
                self.assertTrue(annotations.destructive_hint)
        for name in EXTERNAL_TOOLS:
            with self.subTest(tool=name):
                self.assertTrue(TOOLS[name].annotations.open_world_hint)
        for name in ("execute_blender_code", "execute_blender_code_for_cli", "start_blender_job"):
            annotations = TOOLS[name].annotations
            self.assertTrue(annotations.destructive_hint)
            self.assertFalse(annotations.read_only_hint)
            self.assertIs(annotations.idempotent_hint, False)

    def test_server_metadata_and_entry_point(self):
        self.assertEqual(server.mcp.name, "Blender MCP")
        self.assertEqual(server.mcp.version, blender_mcp.__version__)
        self.assertIn("confirm_unsandboxed=true", server.SERVER_INSTRUCTIONS)
        self.assertIn("loopback", server.SERVER_INSTRUCTIONS)
        with patch.object(server.mcp, "run") as run:
            server.main()
        run.assert_called_once_with()


class InteractiveRequestForwardingTests(unittest.TestCase):
    def assert_request(self, tool_name, expected_method, expected_params, **kwargs):
        calls = []

        def fake_request(method, params=None):
            calls.append((method, params))
            return {"ok": True}

        function = TOOLS[tool_name].fn
        with patch.dict(function.__globals__, {"request": fake_request}):
            result = call_tool(tool_name, **kwargs)
        self.assertEqual(result, {"ok": True})
        self.assertEqual(calls, [(expected_method, expected_params)])

    def test_scene_and_object_tools_forward_payloads(self):
        self.assert_request("get_scene_summary", "scene_summary", None)
        self.assert_request("get_blender_info", "blender_info", None)
        self.assert_request(
            "get_scene_details", "scene_details", {"scene_name": "Shot"}, scene_name="Shot"
        )
        self.assert_request("get_scene_details", "scene_details", {"scene_name": None})
        self.assert_request("get_scene_inventory", "scene_inventory", None)
        self.assert_request("list_scene_objects", "list_objects", None)
        self.assert_request(
            "create_cube",
            "create_cube",
            {"name": "MCP Cube", "size": 2.0, "location": [0, 0, 0]},
        )
        self.assert_request(
            "create_cube",
            "create_cube",
            {"name": "Box", "size": 3, "location": [1, 2, 3]},
            name="Box",
            size=3,
            location=[1, 2, 3],
        )
        self.assert_request(
            "set_object_transform",
            "set_object_transform",
            {"name": "Cube", "location": [1, 0, 0], "rotation_euler": None, "scale": None, "rotation_mode": None},
            name="Cube",
            location=[1, 0, 0],
        )
        self.assert_request(
            "duplicate_object",
            "duplicate_object",
            {"name": "Cube", "new_name": "Copy", "linked": True, "location": None},
            name="Cube",
            new_name="Copy",
            linked=True,
        )
        self.assert_request(
            "select_objects",
            "select_objects",
            {"names": ["A", "B"], "active_name": "B", "deselect_others": False},
            names=["A", "B"],
            active_name="B",
            deselect_others=False,
        )
        self.assert_request(
            "move_object_to_collection",
            "move_object_to_collection",
            {"object_name": "Cube", "collection_name": "Props"},
            object_name="Cube",
            collection_name="Props",
        )
        self.assert_request(
            "set_object_visibility",
            "set_object_visibility",
            {"name": "Cube", "hide_viewport": True, "hide_render": None, "hide_select": None},
            name="Cube",
            hide_viewport=True,
        )

    def test_geometry_tools_forward_payloads(self):
        self.assert_request(
            "create_primitive",
            "create_primitive",
            {
                "primitive_type": "cube",
                "name": None,
                "location": [0, 0, 0],
                "rotation_euler": [0, 0, 0],
                "scale": [1, 1, 1],
                "parameters": {},
            },
            primitive_type="cube",
        )
        self.assert_request(
            "create_primitive",
            "create_primitive",
            {
                "primitive_type": "torus",
                "name": "Ring",
                "location": [1, 0, 0],
                "rotation_euler": [0, 0, 1],
                "scale": [2, 2, 2],
                "parameters": {"major_radius": 2},
            },
            primitive_type="torus",
            name="Ring",
            location=[1, 0, 0],
            rotation_euler=[0, 0, 1],
            scale=[2, 2, 2],
            parameters={"major_radius": 2},
        )
        self.assert_request(
            "get_mesh_info", "mesh_info", {"name": "Cube", "include_geometry": True},
            name="Cube", include_geometry=True,
        )
        self.assert_request(
            "set_mesh_vertex", "set_mesh_vertex",
            {"name": "Cube", "vertex_index": 2, "location": [1, 2, 3]},
            name="Cube", vertex_index=2, location=[1, 2, 3],
        )
        self.assert_request(
            "mesh_operation", "mesh_operation",
            {"name": "Cube", "operation": "subdivide", "parameters": {}},
            name="Cube", operation="subdivide",
        )
        self.assert_request(
            "set_object_mode", "set_object_mode", {"name": "Cube", "mode": "EDIT"},
            name="Cube", mode="EDIT",
        )

    def test_material_and_modifier_tools_forward_payloads(self):
        self.assert_request(
            "create_material", "create_material",
            {"name": "Red", "base_color": [0.8, 0.8, 0.8, 1.0], "metallic": 0.0, "roughness": 0.5, "alpha": 1.0},
            name="Red",
        )
        self.assert_request(
            "assign_material", "assign_material",
            {"object_name": "Cube", "material_name": "Red", "face_indices": [0, 1]},
            object_name="Cube", material_name="Red", face_indices=[0, 1],
        )
        self.assert_request(
            "add_material_node", "add_material_node",
            {"material_name": "Red", "node_type": "ShaderNodeTexNoise", "name": "Noise", "location": [0, 0]},
            material_name="Red", node_type="ShaderNodeTexNoise", name="Noise",
        )
        self.assert_request(
            "set_material_node_input", "set_material_node_input",
            {"material_name": "Red", "node_name": "Principled BSDF", "input_name": "Roughness", "value": 0.25},
            material_name="Red", node_name="Principled BSDF", input_name="Roughness", value=0.25,
        )
        self.assert_request(
            "add_modifier", "add_modifier",
            {"object_name": "Cube", "modifier_type": "BEVEL", "name": "Bevel", "settings": {}},
            object_name="Cube", modifier_type="BEVEL", name="Bevel",
        )
        self.assert_request(
            "set_modifier_settings", "set_modifier_settings",
            {"object_name": "Cube", "modifier_name": "Bevel", "settings": {"width": 0.1}},
            object_name="Cube", modifier_name="Bevel", settings={"width": 0.1},
        )

    def test_lighting_camera_and_world_tools_forward_payloads(self):
        self.assert_request(
            "create_light", "create_light",
            {"name": "Light", "light_type": "POINT", "location": [0, 0, 0], "rotation_euler": [0, 0, 0]},
        )
        self.assert_request(
            "create_light", "create_light",
            {
                "name": "Key", "light_type": "AREA", "location": [1, 2, 3],
                "rotation_euler": [0, 0, 0], "energy": 500, "color": [1, 0.9, 0.8], "size": 2,
            },
            name="Key", light_type="AREA", location=[1, 2, 3], energy=500,
            color=[1, 0.9, 0.8], size=2,
        )
        self.assert_request(
            "create_camera", "create_camera",
            {
                "name": "Camera", "location": [0, -10, 0],
                "rotation_euler": [1.5707963267948966, 0, 0], "lens": 50.0,
                "sensor_width": 36.0, "camera_type": "PERSP", "clip_start": 0.1, "clip_end": 1000.0,
            },
        )
        self.assert_request(
            "aim_camera", "aim_camera",
            {"name": "Camera", "target_point": [0, 0, 0], "target_object": None},
            name="Camera", target_point=[0, 0, 0],
        )
        self.assert_request("get_world_settings", "get_world_settings", None)
        self.assert_request(
            "set_world_background", "set_world_background",
            {"color": [0.05, 0.05, 0.05], "strength": 1.0, "world_name": None},
        )

    def test_animation_file_and_rendering_request_tools_forward_payloads(self):
        self.assert_request(
            "create_keyframe", "create_keyframe",
            {"name": "Cube", "data_path": "location", "frame": 1, "value": [1, 2, 3], "index": -1, "interpolation": None},
            name="Cube", data_path="location", frame=1, value=[1, 2, 3],
        )
        self.assert_request(
            "delete_keyframe", "delete_keyframe",
            {"name": "Cube", "data_path": "location", "frame": 1, "index": 2},
            name="Cube", data_path="location", frame=1, index=2,
        )
        self.assert_request(
            "set_scene_timeline", "set_scene_timeline",
            {"frame_start": 1, "frame_end": 48, "frame_current": None, "fps": 24.0},
            frame_start=1, frame_end=48, fps=24.0,
        )
        self.assert_request("get_file_info", "get_file_info", None)
        self.assert_request(
            "save_blend_file", "save_blend_file",
            {"filepath": None, "overwrite": False, "copy": False},
        )
        self.assert_request(
            "open_blend_file", "open_blend_file",
            {"filepath": "scene.blend", "load_ui": False, "discard_unsaved": True},
            filepath="scene.blend", discard_unsaved=True,
        )
        self.assert_request(
            "export_scene", "export_scene",
            {"filepath": "out.glb", "format": None, "selected_only": False, "overwrite": False},
            filepath="out.glb",
        )
        self.assert_request(
            "import_scene", "import_scene",
            {"filepath": "in.fbx", "format": "fbx"},
            filepath="in.fbx", format="fbx",
        )
        self.assert_request("get_render_settings", "get_render_settings", {"scene_name": None})
        self.assert_request(
            "set_render_settings", "set_render_settings",
            {
                "scene_name": None, "engine": "CYCLES", "resolution_x": 640, "resolution_y": None,
                "resolution_percentage": None, "film_transparent": None, "file_format": None,
                "color_mode": None, "samples": 32, "filepath": None,
            },
            engine="CYCLES", resolution_x=640, samples=32,
        )
        self.assert_request(
            "capture_screenshot", "capture_screenshot",
            {"output_path": "/tmp/shot.png", "overwrite": True},
            output_path="/tmp/shot.png", overwrite=True,
        )


class SafeExecutionAndBackgroundToolTests(unittest.TestCase):
    def test_execute_blender_code_requires_explicit_confirmation(self):
        with patch("blender_mcp.tools.execution.request") as request:
            with self.assertRaisesRegex(PermissionError, "confirm_unsandboxed=true"):
                call_tool("execute_blender_code", code="print('hi')")
        request.assert_not_called()

    def test_execute_blender_code_forwards_after_confirmation(self):
        with patch("blender_mcp.tools.execution.request", return_value={"stdout": "hi"}) as request:
            result = call_tool("execute_blender_code", code="print('hi')", confirm_unsandboxed=True)
        self.assertEqual(result, {"stdout": "hi"})
        request.assert_called_once_with(
            "execute_python", {"code": "print('hi')", "confirm_unsandboxed": True}
        )

    def test_background_execution_tools_require_confirmation(self):
        with patch("blender_mcp.tools.background.background_jobs.start") as start:
            with self.assertRaisesRegex(PermissionError, "confirm_unsandboxed=true"):
                call_tool("start_blender_job", blend_file="a.blend", code="result = 1")
        start.assert_not_called()

        with patch("blender_mcp.tools.background.execute_background_code") as execute:
            with self.assertRaisesRegex(PermissionError, "confirm_unsandboxed=true"):
                call_tool("execute_blender_code_for_cli", blend_file="a.blend", code="result = 1")
        execute.assert_not_called()

    def test_background_job_tools_forward_arguments(self):
        with patch(
            "blender_mcp.tools.background.background_jobs.start",
            return_value={"job_id": "j", "state": "running"},
        ) as start:
            result = call_tool(
                "start_blender_job",
                blend_file="scene.blend",
                code="result = 1",
                blender_executable="/opt/blender",
                timeout_seconds=60,
                confirm_unsandboxed=True,
            )
        self.assertEqual(result, {"job_id": "j", "state": "running"})
        start.assert_called_once_with("scene.blend", "result = 1", "/opt/blender", 60)

        with patch(
            "blender_mcp.tools.background.background_jobs.status",
            return_value={"state": "completed"},
        ) as status:
            self.assertEqual(call_tool("get_blender_job_status", job_id="j"), {"state": "completed"})
        status.assert_called_once_with("j")

        with patch(
            "blender_mcp.tools.background.background_jobs.cancel",
            return_value={"cancelled": True},
        ) as cancel:
            self.assertEqual(call_tool("cancel_blender_job", job_id="j"), {"cancelled": True})
        cancel.assert_called_once_with("j")

        with patch(
            "blender_mcp.tools.background.execute_background_code",
            return_value={"result": 2},
        ) as execute:
            result = call_tool(
                "execute_blender_code_for_cli",
                blend_file="scene.blend",
                code="result = 2",
                blender_executable="/opt/blender",
                timeout_seconds=30,
                confirm_unsandboxed=True,
            )
        self.assertEqual(result, {"result": 2})
        execute.assert_called_once_with("scene.blend", "result = 2", "/opt/blender", 30)

    def test_blendfile_inspection_tools_forward_arguments(self):
        with patch(
            "blender_mcp.tools.background.inspect_blendfile_summary",
            return_value={"summary": {}},
        ) as summary:
            result = call_tool(
                "get_blendfile_summary_datablocks",
                blend_file="scene.blend",
                blender_executable="/opt/blender",
            )
        self.assertEqual(result, {"summary": {}})
        summary.assert_called_once_with("scene.blend", "/opt/blender")

        with patch(
            "blender_mcp.tools.background.inspect_blendfile_diagnostics",
            return_value={"diagnostics": {}},
        ) as diagnostics:
            result = call_tool(
                "get_blendfile_diagnostics",
                blend_file="broken.blend",
                blender_executable="/opt/blender",
            )
        self.assertEqual(result, {"diagnostics": {}})
        diagnostics.assert_called_once_with("broken.blend", "/opt/blender")

    def test_render_tool_wrappers_forward_arguments(self):
        with patch(
            "blender_mcp.tools.rendering.start_viewport_render",
            return_value={"job_id": "render"},
        ) as viewport:
            result = call_tool(
                "render_viewport_to_path",
                blend_file="scene.blend",
                output_path="out.png",
                blender_executable="/opt/blender",
                timeout_seconds=90,
                overwrite=True,
            )
        self.assertEqual(result, {"job_id": "render"})
        viewport.assert_called_once_with("scene.blend", "out.png", "/opt/blender", 90, True)

        with patch(
            "blender_mcp.tools.rendering.start_thumbnail_render",
            return_value={"job_id": "thumb"},
        ) as thumbnail:
            result = call_tool(
                "render_thumbnail_to_path",
                blend_file="scene.blend",
                output_path="thumb.png",
                blender_executable="/opt/blender",
                timeout_seconds=30,
                overwrite=False,
                max_dimension=256,
            )
        self.assertEqual(result, {"job_id": "thumb"})
        thumbnail.assert_called_once_with("scene.blend", "thumb.png", "/opt/blender", 30, False, 256)


if __name__ == "__main__":
    unittest.main()
