"""Tests for material, modifier, lighting, camera, world, and animation operations."""

import math
import unittest
from unittest.mock import patch

from addon_test_utils import reset_addon_environment, state

from blender_mcp_bridge import operations
from blender_mcp_bridge import ops_materials, ops_modifiers
from blender_mcp_bridge import settings as addon_settings
from fake_blender import FakeModifier


def run(method, params=None):
    return operations.handle_request(method, params or {})


class MaterialTests(unittest.TestCase):
    def setUp(self):
        reset_addon_environment()

    def test_create_list_update_and_delete_material(self):
        created = run(
            "create_material",
            {"name": "Red", "base_color": [1, 0, 0], "metallic": 0.25, "roughness": 0.4, "alpha": 0.9},
        )
        self.assertEqual(created["name"], "Red")
        self.assertEqual(created["base_color"], [1.0, 0.0, 0.0, 1.0])
        self.assertEqual(created["metallic"], 0.25)
        self.assertEqual(created["roughness"], 0.4)
        self.assertEqual(created["alpha"], 0.9)
        self.assertTrue(created["use_nodes"])
        self.assertEqual(created["node_count"], 2)
        self.assertEqual(created["link_count"], 1)

        listing = run("list_materials")
        self.assertEqual(listing["count"], 1)
        self.assertEqual(listing["materials"][0]["name"], "Red")

        with self.assertRaisesRegex(ValueError, "already exists"):
            run("create_material", {"name": "Red"})
        with self.assertRaisesRegex(ValueError, "at most 1.0"):
            run("create_material", {"name": "Bad", "base_color": [2, 0, 0]})
        with self.assertRaisesRegex(ValueError, "100 to 128 characters|1 to 128 characters"):
            run("create_material", {"name": "x" * 129})

        updated = run(
            "update_material",
            {
                "material_name": "Red",
                "roughness": 0.75,
                "specular": 0.6,
                "emission_strength": 5.0,
                "ior": 1.5,
            },
        )
        self.assertEqual(updated["changed"], ["roughness", "specular", "ior", "emission_strength"])
        self.assertEqual(updated["material"]["roughness"], 0.75)
        self.assertEqual(updated["material"]["specular"], 0.6)
        self.assertEqual(updated["material"]["emission_strength"], 5.0)

        with self.assertRaisesRegex(ValueError, "Provide at least one material property"):
            run("update_material", {"material_name": "Red"})
        with self.assertRaisesRegex(ValueError, "at most 1.0"):
            run("update_material", {"material_name": "Red", "roughness": 2.0})
        with self.assertRaisesRegex(ValueError, "at most 3.0"):
            run("update_material", {"material_name": "Red", "ior": 3.5})
        with self.assertRaisesRegex(ValueError, "No material named"):
            run("update_material", {"material_name": "Missing", "roughness": 0.5})

        removed = run("delete_material", {"material_name": "Red"})
        self.assertEqual(removed, {"removed": "Red"})
        self.assertEqual(run("list_materials")["count"], 0)

    def test_update_material_prechecks_all_sockets_before_mutating(self):
        run("create_material", {"name": "Green", "metallic": 0.1, "roughness": 0.2})
        original_find = ops_materials.find_node_input

        def find_without_roughness(node, aliases):
            if aliases == ops_materials.PRINCIPLED_INPUTS["roughness"]:
                return None
            return original_find(node, aliases)

        with patch.object(ops_materials, "find_node_input", side_effect=find_without_roughness):
            with self.assertRaisesRegex(ValueError, "compatible roughness input"):
                run(
                    "update_material",
                    {"material_name": "Green", "metallic": 0.9, "roughness": 0.8},
                )
        summary = run("list_materials")["materials"][0]
        self.assertEqual(summary["metallic"], 0.1)
        self.assertEqual(summary["roughness"], 0.2)

    def test_assign_material_to_object_and_faces(self):
        run("create_primitive", {"primitive_type": "cube", "name": "Cube"})
        run("create_material", {"name": "Red", "base_color": [1, 0, 0]})
        run("create_material", {"name": "Blue", "base_color": [0, 0, 1]})

        object_assignment = run("assign_material", {"object_name": "Cube", "material_name": "Red"})
        self.assertEqual(object_assignment["slot_index"], 0)
        self.assertIsNone(object_assignment["assigned_faces"])
        cube = state.data.objects.get("Cube")
        self.assertEqual(cube.active_material.name, "Red")

        face_assignment = run(
            "assign_material",
            {"object_name": "Cube", "material_name": "Blue", "face_indices": [0, 1]},
        )
        self.assertEqual(face_assignment["slot_index"], 1)
        self.assertEqual(face_assignment["assigned_faces"], 2)
        self.assertEqual(cube.data.polygons[0].material_index, 1)
        self.assertEqual(cube.data.polygons[1].material_index, 1)
        self.assertEqual(cube.data.polygons[2].material_index, 0)

        reuse = run(
            "assign_material",
            {"object_name": "Cube", "material_name": "Red", "face_indices": [2]},
        )
        self.assertEqual(reuse["slot_index"], 0)
        self.assertEqual(cube.data.polygons[2].material_index, 0)

        with self.assertRaisesRegex(ValueError, "non-empty list"):
            run("assign_material", {"object_name": "Cube", "material_name": "Red", "face_indices": []})
        with self.assertRaisesRegex(ValueError, "at most 5"):
            run("assign_material", {"object_name": "Cube", "material_name": "Red", "face_indices": [6]})
        with self.assertRaisesRegex(ValueError, "does not support material assignment"):
            run("assign_material", {"object_name": "Camera", "material_name": "Red"})
        with self.assertRaisesRegex(ValueError, "No material named"):
            run("assign_material", {"object_name": "Cube", "material_name": "Missing"})

    def test_material_node_graph_editing(self):
        run("create_material", {"name": "Red"})
        listed = run("list_material_nodes", {"material_name": "Red"})
        self.assertEqual([node["name"] for node in listed["nodes"]], ["Principled BSDF", "Material Output"])
        self.assertEqual(len(listed["links"]), 1)
        self.assertEqual(listed["links"][0]["from_node"], "Principled BSDF")

        added = run(
            "add_material_node",
            {"material_name": "Red", "node_type": "ShaderNodeTexNoise", "name": "Noise", "location": [1, 2]},
        )
        self.assertEqual(added["node"]["name"], "Noise")
        self.assertEqual(added["node"]["type"], "TEX_NOISE")
        self.assertEqual(added["node"]["location"], [1.0, 2.0])
        self.assertEqual(added["node"]["inputs"][0]["name"], "Scale")
        with self.assertRaisesRegex(ValueError, "already exists"):
            run(
                "add_material_node",
                {"material_name": "Red", "node_type": "ShaderNodeTexNoise", "name": "Noise"},
            )
        with self.assertRaisesRegex(ValueError, "node_type must be a string"):
            run("add_material_node", {"material_name": "Red", "node_type": 5})
        with self.assertRaisesRegex(ValueError, "exactly 2 numbers"):
            run(
                "add_material_node",
                {"material_name": "Red", "node_type": "ShaderNodeTexNoise", "location": [1, 2, 3]},
            )

        updated = run(
            "set_material_node_input",
            {"material_name": "Red", "node_name": "Noise", "input_name": "Scale", "value": 3.5},
        )
        self.assertEqual(updated, {"material": "Red", "node": "Noise", "input": "Scale", "value": 3.5})
        alias = run(
            "set_material_node_input",
            {"material_name": "Red", "node_name": "Principled BSDF", "input_name": "Specular", "value": 0.3},
        )
        self.assertEqual(alias["input"], "Specular IOR Level")
        self.assertEqual(alias["value"], 0.3)

        with self.assertRaisesRegex(ValueError, "does not exist"):
            run(
                "set_material_node_input",
                {"material_name": "Red", "node_name": "Missing", "input_name": "Scale", "value": 1},
            )
        with self.assertRaisesRegex(ValueError, "has no input named"):
            run(
                "set_material_node_input",
                {"material_name": "Red", "node_name": "Noise", "input_name": "Missing", "value": 1},
            )
        with self.assertRaisesRegex(ValueError, "finite"):
            run(
                "set_material_node_input",
                {"material_name": "Red", "node_name": "Noise", "input_name": "Scale", "value": float("nan")},
            )
        with self.assertRaisesRegex(ValueError, "depth 3"):
            run(
                "set_material_node_input",
                {
                    "material_name": "Red",
                    "node_name": "Noise",
                    "input_name": "Scale",
                    "value": [[[["bad"]]]],
                },
            )
        with self.assertRaisesRegex(ValueError, "at most 1024"):
            run(
                "set_material_node_input",
                {
                    "material_name": "Red",
                    "node_name": "Noise",
                    "input_name": "Scale",
                    "value": "x" * 1025,
                },
            )

        linked = run(
            "connect_material_nodes",
            {
                "material_name": "Red",
                "from_node": "Noise",
                "from_output": "Fac",
                "to_node": "Principled BSDF",
                "to_input": "Roughness",
            },
        )
        self.assertEqual(linked["from_socket"], "Fac")
        self.assertEqual(linked["to_socket"], "Roughness")
        listed = run("list_material_nodes", {"material_name": "Red"})
        self.assertEqual(len(listed["links"]), 2)
        self.assertIn(
            {"from_node": "Noise", "from_socket": "Fac", "to_node": "Principled BSDF", "to_socket": "Roughness"},
            listed["links"],
        )

        with self.assertRaisesRegex(ValueError, "Available: Fac, Color"):
            run(
                "connect_material_nodes",
                {
                    "material_name": "Red",
                    "from_node": "Noise",
                    "from_output": "Missing",
                    "to_node": "Principled BSDF",
                    "to_input": "Roughness",
                },
            )
        with self.assertRaisesRegex(ValueError, "has no input named"):
            run(
                "connect_material_nodes",
                {
                    "material_name": "Red",
                    "from_node": "Noise",
                    "from_output": "Fac",
                    "to_node": "Principled BSDF",
                    "to_input": "Missing",
                },
            )
        with self.assertRaisesRegex(ValueError, "does not exist"):
            run(
                "connect_material_nodes",
                {
                    "material_name": "Red",
                    "from_node": "Missing",
                    "from_output": "Fac",
                    "to_node": "Principled BSDF",
                    "to_input": "Roughness",
                },
            )

        removed = run("remove_material_node", {"material_name": "Red", "node_name": "Noise"})
        self.assertEqual(removed, {"material": "Red", "removed": "Noise"})
        self.assertEqual(len(run("list_material_nodes", {"material_name": "Red"})["links"]), 1)
        with self.assertRaisesRegex(ValueError, "does not exist"):
            run("remove_material_node", {"material_name": "Red", "node_name": "Noise"})


class FailingModifier(FakeModifier):
    def __init__(self, name, modifier_type):
        super().__init__(name, modifier_type)
        object.__setattr__(self, "_offset_value", 0.0)

    @property
    def offset(self):
        return self._offset_value

    @offset.setter
    def offset(self, value):
        if value > 1:
            raise ValueError("offset is too large")
        object.__setattr__(self, "_offset_value", value)


class ModifierTests(unittest.TestCase):
    def setUp(self):
        reset_addon_environment()
        run("create_primitive", {"primitive_type": "cube", "name": "Cube"})

    def test_add_list_configure_apply_and_remove_modifiers(self):
        added = run(
            "add_modifier",
            {
                "object_name": "Cube",
                "modifier_type": "subsurf",
                "name": "Sub",
                "settings": {"levels": 2, "render_levels": 3},
            },
        )
        self.assertEqual(added["modifier"]["name"], "Sub")
        self.assertEqual(added["modifier"]["type"], "SUBSURF")
        self.assertEqual(added["settings_changed"], ["levels", "render_levels"])
        self.assertEqual(added["modifier"]["settings"]["levels"], 2)
        self.assertEqual(added["modifier"]["settings"]["render_levels"], 3)

        listing = run("list_modifiers", {"object_name": "Cube"})
        self.assertEqual(len(listing["modifiers"]), 1)

        with self.assertRaisesRegex(ValueError, "already has a modifier"):
            run("add_modifier", {"object_name": "Cube", "modifier_type": "BEVEL", "name": "Sub"})
        with self.assertRaisesRegex(ValueError, "Could not add modifier type"):
            run("add_modifier", {"object_name": "Cube", "modifier_type": "TELEPORT"})
        with self.assertRaisesRegex(ValueError, "does not support settings"):
            run(
                "add_modifier",
                {"object_name": "Cube", "modifier_type": "BEVEL", "name": "Bad", "settings": {"bogus": 1}},
            )
        self.assertEqual(len(run("list_modifiers", {"object_name": "Cube"})["modifiers"]), 1)

        updated = run(
            "set_modifier_settings",
            {"object_name": "Cube", "modifier_name": "Sub", "settings": {"levels": 1, "show_render": False}},
        )
        self.assertEqual(updated["settings_changed"], ["levels", "show_render"])
        self.assertEqual(updated["modifier"]["settings"]["levels"], 1)
        self.assertFalse(updated["modifier"]["show_render"])

        invalid_settings = [
            ({"settings": {"_hidden": 1}}, "Invalid modifier setting name"),
            ({"settings": {"missing": 1}}, "does not support settings"),
            ({"settings": {"levels": float("inf")}}, "finite numbers"),
            ({"settings": {"levels": {"nested": 1}}}, "JSON-compatible"),
            ({"settings": None}, "settings must be a JSON object"),
            ({"settings": {"collection": "Missing"}}, "No collection named"),
        ]
        for extra, expected in invalid_settings:
            with self.subTest(extra=extra):
                params = {"object_name": "Cube", "modifier_name": "Sub", **extra}
                with self.assertRaisesRegex(ValueError, expected):
                    run("set_modifier_settings", params)
        self.assertEqual(
            run("list_modifiers", {"object_name": "Cube"})["modifiers"][0]["settings"]["levels"],
            1,
        )

        run("create_collection", {"name": "Props"})
        run("create_cube", {"name": "Target"})
        resolved = run(
            "set_modifier_settings",
            {
                "object_name": "Cube",
                "modifier_name": "Sub",
                "settings": {"object": "Target", "collection": "Props"},
            },
        )
        self.assertEqual(resolved["modifier"]["settings"]["object"], "Target")
        self.assertEqual(resolved["modifier"]["settings"]["collection"], "Props")

        applied = run("apply_modifier", {"object_name": "Cube", "modifier_name": "Sub"})
        self.assertEqual(applied, {"object": "Cube", "applied": "Sub", "modifiers": []})

        run("add_modifier", {"object_name": "Cube", "modifier_type": "BEVEL", "name": "Bevel"})
        removed = run("remove_modifier", {"object_name": "Cube", "modifier_name": "Bevel"})
        self.assertEqual(removed, {"object": "Cube", "removed": "Bevel", "modifiers": []})
        with self.assertRaisesRegex(ValueError, "has no modifier named"):
            run("apply_modifier", {"object_name": "Cube", "modifier_name": "Bevel"})
        with self.assertRaisesRegex(ValueError, "has no modifier named"):
            run("remove_modifier", {"object_name": "Cube", "modifier_name": "Bevel"})

    def test_modifier_setting_failure_rolls_back_partial_changes(self):
        run("add_modifier", {"object_name": "Cube", "modifier_type": "BEVEL", "name": "Risky"})
        cube = state.data.objects.get("Cube")
        cube.modifiers._items[-1] = FailingModifier("Risky", "BEVEL")
        with self.assertRaisesRegex(ValueError, "Could not set modifier setting 'offset'"):
            run(
                "set_modifier_settings",
                {
                    "object_name": "Cube",
                    "modifier_name": "Risky",
                    "settings": {"segments": 4, "offset": 2.0},
                },
            )
        modifier = cube.modifiers.get("Risky")
        self.assertEqual(modifier.segments, 2)
        self.assertEqual(modifier.offset, 0.0)

    def test_modifier_apply_operator_failure_is_wrapped(self):
        run("add_modifier", {"object_name": "Cube", "modifier_type": "BEVEL", "name": "Bevel"})
        with patch.object(state.bpy.ops.object, "modifier_apply", side_effect=RuntimeError("context wrong")):
            with self.assertRaisesRegex(RuntimeError, "Could not apply modifier"):
                run("apply_modifier", {"object_name": "Cube", "modifier_name": "Bevel"})
        with self.assertRaisesRegex(ValueError, "No object named"):
            run("list_modifiers", {"object_name": "Missing"})


class LightingCameraWorldTests(unittest.TestCase):
    def setUp(self):
        reset_addon_environment()

    def test_light_creation_configuration_and_validation(self):
        point = run("create_light", {"name": "Key"})
        self.assertEqual(point["light_type"], "POINT")
        self.assertEqual(point["energy"], 1000.0)
        self.assertEqual(point["size"], 0.25)
        self.assertEqual(point["object"]["location"], [0.0, 0.0, 0.0])

        area = run(
            "create_light",
            {
                "name": "Fill",
                "light_type": "area",
                "energy": 500,
                "color": [1, 0.5, 0],
                "size": 2.0,
                "location": [1, 2, 3],
            },
        )
        self.assertEqual(area["light_type"], "AREA")
        self.assertEqual(area["energy"], 500.0)
        self.assertEqual(area["color"], [1.0, 0.5, 0.0])
        self.assertEqual(area["size"], 2.0)

        spot = run(
            "create_light",
            {"name": "Spot", "light_type": "SPOT", "spot_size": 0.5, "spot_blend": 0.2},
        )
        self.assertAlmostEqual(spot["spot_size"], 0.5)
        self.assertAlmostEqual(spot["spot_blend"], 0.2)
        sun = run("create_light", {"name": "Sun", "light_type": "SUN"})
        self.assertEqual(sun["energy"], 3.0)

        self.assertEqual(run("list_lights")["count"], 4)

        configured = run(
            "configure_light",
            {"name": "Fill", "energy": 750, "color": [1, 0.9, 0.8], "size": 3.0, "location": [0, 0, 5]},
        )
        self.assertEqual(configured["changed"], ["energy", "color", "size", "location"])
        self.assertEqual(configured["light"]["energy"], 750.0)
        self.assertEqual(configured["light"]["size"], 3.0)

        spot_configured = run(
            "configure_light", {"name": "Spot", "spot_size": 1.0, "spot_blend": 0.5}
        )
        self.assertEqual(spot_configured["changed"], ["spot_size", "spot_blend"])

        error_cases = [
            ({"name": "Bad", "light_type": "LASER"}, "light_type must be"),
            ({"name": "Key"}, "already exists"),
            ({"name": "BadColor", "color": [2, 0, 0]}, "at most 1.0"),
            ({"name": "BigSun", "light_type": "SUN", "size": 4.0}, "at most pi"),
            ({"name": "BadSpot", "light_type": "SPOT", "spot_size": 4.0}, "at most"),
        ]
        for params, expected in error_cases:
            with self.subTest(params=params):
                with self.assertRaisesRegex(ValueError, expected):
                    run("create_light", params)

        configure_errors = [
            ({"name": "Key", "spot_size": 0.5}, "SPOT lights"),
            ({"name": "Key"}, "Provide at least one"),
            ({"name": "Sun", "size": 4.0}, "at most pi"),
            ({"name": "Camera", "energy": 10}, "not a light"),
            ({"name": "Missing", "energy": 10}, "No object named"),
            ({"name": "Key", "energy": -1}, "at least 0.0"),
        ]
        for params, expected in configure_errors:
            with self.subTest(params=params):
                with self.assertRaisesRegex(ValueError, expected):
                    run("configure_light", params)

    def test_light_and_camera_creation_use_blender_36_compatible_object_api(self):
        light = run("create_light", {"name": "Audit Light", "light_type": "AREA", "location": [1, 2, 3]})
        self.assertEqual(light["object"]["name"], "Audit Light")
        camera = run("create_camera", {"name": "Audit Camera", "location": [4, 5, 6]})
        self.assertEqual(camera["object"]["name"], "Audit Camera")

    def test_camera_creation_aiming_and_configuration(self):
        initial = run("list_cameras")
        self.assertEqual(initial["active_camera"], "Camera")
        self.assertEqual(len(initial["cameras"]), 1)

        created = run(
            "create_camera",
            {
                "name": "Cam2",
                "location": [0, -5, 0],
                "target_point": [0, 0, 0],
                "lens": 35,
                "set_active": True,
            },
        )
        self.assertTrue(created["is_active"])
        self.assertEqual(created["lens"], 35.0)
        self.assertAlmostEqual(created["object"]["rotation_euler"][0], math.pi / 2, places=5)
        self.assertEqual(run("list_cameras")["active_camera"], "Cam2")

        run("create_cube", {"name": "Target"})
        aimed = run("aim_camera", {"name": "Cam2", "target_object": "Target"})
        self.assertEqual(aimed["camera"], "Cam2")

        configured = run(
            "configure_camera",
            {
                "name": "Cam2",
                "lens": 50,
                "sensor_width": 24,
                "camera_type": "ORTHO",
                "ortho_scale": 10,
                "clip_start": 0.5,
                "clip_end": 100,
                "target_point": [1, 0, 0],
            },
        )
        self.assertEqual(
            configured["changed"],
            ["lens", "sensor_width", "camera_type", "ortho_scale", "clip_start", "clip_end", "aim"],
        )
        self.assertEqual(configured["camera"]["camera_type"], "ORTHO")
        self.assertEqual(configured["camera"]["ortho_scale"], 10.0)

        positioned = run("configure_camera", {"name": "Cam2", "location": [2, -4, 3]})
        self.assertEqual(positioned["changed"], ["location"])
        self.assertEqual(positioned["camera"]["object"]["location"], [2.0, -4.0, 3.0])

        active = run("set_active_camera", {"name": "Camera"})
        self.assertEqual(active, {"active_camera": "Camera"})

        create_errors = [
            ({"name": "BadType", "camera_type": "FISHEYE"}, "camera_type must be"),
            ({"name": "BadClip", "clip_start": 10, "clip_end": 5}, "clip_end must be greater"),
            ({"name": "BadAim", "target_point": [0, 0, 0], "target_object": "Target"}, "not both"),
            ({"name": "SamePlace", "location": [1, 2, 3], "target_point": [1, 2, 3]}, "must be different"),
            ({"name": "Cam2"}, "already exists"),
        ]
        for params, expected in create_errors:
            with self.subTest(params=params):
                with self.assertRaisesRegex(ValueError, expected):
                    run("create_camera", params)

        configure_errors = [
            ({"name": "Cam2"}, "Provide at least one"),
            ({"name": "Cam2", "camera_type": "BAD"}, "camera_type must be"),
            ({"name": "Cam2", "clip_start": 200}, "clip_end must be greater"),
            ({"name": "Target", "lens": 35}, "not a camera"),
        ]
        for params, expected in configure_errors:
            with self.subTest(params=params):
                with self.assertRaisesRegex(ValueError, expected):
                    run("configure_camera", params)

        with self.assertRaisesRegex(ValueError, "Provide either"):
            run("aim_camera", {"name": "Camera"})
        with self.assertRaisesRegex(ValueError, "not a camera"):
            run("set_active_camera", {"name": "Target"})
        with self.assertRaisesRegex(ValueError, "must be different"):
            camera = state.data.objects.get("Camera")
            run("aim_camera", {"name": "Camera", "target_point": list(camera.location)})

    def test_world_background_configuration_and_rollback(self):
        initial = run("get_world_settings")
        self.assertEqual(initial["world"], "World")
        self.assertFalse(initial["use_nodes"])
        self.assertEqual(initial["color"], [0.05, 0.05, 0.05])

        updated = run("set_world_background", {"color": [0.1, 0.2, 0.3], "strength": 2.0})
        self.assertEqual(updated["world"], "World")
        self.assertTrue(updated["use_nodes"])
        self.assertEqual(updated["color"], [0.1, 0.2, 0.3])
        self.assertEqual(updated["background_color"], [0.1, 0.2, 0.3, 1.0])
        self.assertEqual(updated["background_strength"], 2.0)

        created = run(
            "set_world_background",
            {"world_name": "Studio", "color": [0.5, 0.5, 0.5], "strength": 0.25},
        )
        self.assertEqual(created["world"], "Studio")
        self.assertIs(state.context.scene.world, state.data.worlds.get("Studio"))
        self.assertIsNotNone(state.data.worlds.get("Studio"))

        with self.assertRaisesRegex(ValueError, "at most 1.0"):
            run("set_world_background", {"color": [2, 0, 0]})
        with self.assertRaisesRegex(ValueError, "at least 0.0"):
            run("set_world_background", {"strength": -1})

        with patch.object(operations.ops_lighting, "find_node_input", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "missing Color or Strength inputs"):
                run("set_world_background", {"world_name": "Broken"})
        self.assertIsNone(state.data.worlds.get("Broken"))
        self.assertEqual(state.context.scene.world.name, "Studio")

        state.context.scene.world = None
        self.assertEqual(run("get_world_settings"), {"world": None})
        fallback = run("set_world_background", {"color": [0.2, 0.2, 0.2]})
        self.assertEqual(fallback["world"], "MCP World")


class AnimationTests(unittest.TestCase):
    def setUp(self):
        reset_addon_environment()
        run("create_primitive", {"primitive_type": "cube", "name": "Cube"})

    def test_keyframes_listing_interpolation_and_deletion(self):
        self.assertEqual(run("list_animation", {"name": "Cube"}), {"object": "Cube", "has_animation": False})

        first = run(
            "create_keyframe",
            {"name": "Cube", "data_path": "location", "frame": 1, "value": [0, 0, 0]},
        )
        self.assertTrue(first["has_animation"])
        self.assertEqual(first["total_fcurves"], 3)
        self.assertEqual(len(first["fcurves"]), 3)
        self.assertEqual(first["frame_range"], [1.0, 1.0])

        second = run(
            "create_keyframe",
            {
                "name": "Cube",
                "data_path": "location",
                "frame": 10,
                "value": [2, 0, 1],
                "interpolation": "LINEAR",
            },
        )
        self.assertEqual(second["frame_range"], [1.0, 10.0])
        location_fcurve = next(
            fcurve for fcurve in second["fcurves"] if fcurve["array_index"] == 0
        )
        points_by_frame = {point["frame"]: point for point in location_fcurve["keyframes"]}
        self.assertEqual(points_by_frame[1.0]["interpolation"], "BEZIER")
        self.assertEqual(points_by_frame[10.0]["interpolation"], "LINEAR")
        self.assertEqual(points_by_frame[10.0]["value"], 2.0)

        component = run(
            "create_keyframe",
            {"name": "Cube", "data_path": "scale", "frame": 5, "value": 3, "index": 1},
        )
        self.assertIn("scale", {fcurve["data_path"] for fcurve in component["fcurves"]})
        self.assertEqual(state.data.objects.get("Cube").scale[1], 3.0)

        hidden = run(
            "create_keyframe",
            {"name": "Cube", "data_path": "hide_render", "frame": 1, "value": True},
        )
        self.assertIn("hide_render", {fcurve["data_path"] for fcurve in hidden["fcurves"]})

        listed = run("list_animation", {"name": "Cube"})
        self.assertEqual(listed["action"], "CubeAction")
        self.assertTrue(listed["has_animation"])
        self.assertEqual(listed["total_fcurves"], 5)

        interpolated = run(
            "set_animation_interpolation",
            {"name": "Cube", "interpolation": "constant", "data_path": "location"},
        )
        self.assertEqual(interpolated["interpolation"], "CONSTANT")
        self.assertEqual(interpolated["updated_keyframes"], 6)

        deleted = run(
            "delete_keyframe",
            {"name": "Cube", "data_path": "location", "frame": 10},
        )
        self.assertEqual(deleted["removed"], 3)
        self.assertEqual(deleted["animation"]["frame_range"], [1.0, 5.0])
        missing = run(
            "delete_keyframe",
            {"name": "Cube", "data_path": "rotation_euler", "frame": 10},
        )
        self.assertEqual(missing["removed"], 0)

        cleared = run("clear_animation", {"name": "Cube"})
        self.assertEqual(cleared, {"object": "Cube", "cleared": True})
        self.assertEqual(run("clear_animation", {"name": "Cube"})["cleared"], False)
        self.assertFalse(run("list_animation", {"name": "Cube"})["has_animation"])

    def test_keyframe_validation(self):
        cases = [
            ({"name": "Cube", "data_path": "bogus", "frame": 1, "value": 1}, "data_path must be one of"),
            ({"name": "Cube", "data_path": "location", "frame": 1, "value": [1, 2]}, "exactly 3 numbers"),
            ({"name": "Cube", "data_path": "location", "frame": 1, "value": [1, 2, 3], "index": 3}, "between 0 and 2"),
            ({"name": "Cube", "data_path": "scale", "frame": 1, "value": 1, "index": -2}, "at least -1"),
            ({"name": "Cube", "data_path": "hide_render", "frame": 1, "value": "yes"}, "must be a boolean"),
            (
                {"name": "Cube", "data_path": "location", "frame": 1, "value": [1, 2, 3], "interpolation": "WIGGLE"},
                "interpolation must be one of",
            ),
            ({"name": "Missing", "data_path": "location", "frame": 1, "value": [1, 2, 3]}, "No object named"),
        ]
        for params, expected in cases:
            with self.subTest(params=params):
                with self.assertRaisesRegex(ValueError, expected):
                    run("create_keyframe", params)

        state.data.objects.get("Cube").animation_data = None
        run(
            "create_keyframe",
            {"name": "Cube", "data_path": "location", "frame": 1, "value": [0, 0, 0]},
        )
        with self.assertRaisesRegex(ValueError, "interpolation must be one of"):
            run("set_animation_interpolation", {"name": "Cube", "interpolation": "NOPE"})
        with self.assertRaisesRegex(ValueError, "data_path must be one of"):
            run(
                "set_animation_interpolation",
                {"name": "Cube", "interpolation": "LINEAR", "data_path": "bogus"},
            )
        run("clear_animation", {"name": "Cube"})
        with self.assertRaisesRegex(ValueError, "has no animation data"):
            run("set_animation_interpolation", {"name": "Cube", "interpolation": "LINEAR"})

    def test_timeline_get_and_set(self):
        timeline = run("get_scene_timeline")
        self.assertEqual(
            {
                "scene": timeline["scene"],
                "frame_start": timeline["frame_start"],
                "frame_end": timeline["frame_end"],
                "frame_current": timeline["frame_current"],
                "effective_fps": timeline["effective_fps"],
            },
            {"scene": "Scene", "frame_start": 1, "frame_end": 250, "frame_current": 1, "effective_fps": 24.0},
        )

        updated = run(
            "set_scene_timeline",
            {"frame_start": 5, "frame_end": 50, "frame_current": 11, "fps": 23.976},
        )
        self.assertEqual(updated["changed"], ["frame_start", "frame_end", "frame_current", "fps"])
        self.assertEqual(updated["frame_start"], 5)
        self.assertEqual(updated["frame_end"], 50)
        self.assertEqual(updated["frame_current"], 11)
        self.assertAlmostEqual(updated["effective_fps"], 23.976, places=3)
        self.assertEqual(updated["fps"], 24)
        self.assertAlmostEqual(updated["fps_base"], 1.001001, places=5)

        exact = run("set_scene_timeline", {"fps": 30})
        self.assertEqual(exact["fps"], 30)
        self.assertEqual(exact["fps_base"], 1.0)
        self.assertEqual(exact["changed"], ["fps"])

        with self.assertRaisesRegex(ValueError, "must not exceed"):
            run("set_scene_timeline", {"frame_start": 100, "frame_end": 50})
        with self.assertRaisesRegex(ValueError, "at least 1.0"):
            run("set_scene_timeline", {"fps": 0})
        with self.assertRaisesRegex(ValueError, "Provide at least one"):
            run("set_scene_timeline", {})
        with self.assertRaisesRegex(ValueError, "must be an integer"):
            run("set_scene_timeline", {"frame_start": 1.5})


if __name__ == "__main__":
    unittest.main()
