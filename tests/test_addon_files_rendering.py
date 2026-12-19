"""Tests for render settings, screenshots, project files, and import/export operations."""

import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from addon_test_utils import reset_addon_environment, state

from blender_mcp_bridge import operations


def run(method, params=None):
    return operations.handle_request(method, params or {})


class RenderSettingsTests(unittest.TestCase):
    def setUp(self):
        reset_addon_environment()

    def test_get_render_settings_reports_scene_defaults(self):
        settings = run("get_render_settings")
        self.assertEqual(settings["scene"], "Scene")
        self.assertEqual(settings["engine"], "BLENDER_EEVEE")
        self.assertEqual(settings["resolution_x"], 1920)
        self.assertEqual(settings["resolution_y"], 1080)
        self.assertEqual(settings["resolution_percentage"], 100)
        self.assertEqual(settings["file_format"], "PNG")
        self.assertEqual(settings["color_mode"], "RGBA")
        self.assertEqual(settings["cycles_samples"], 128)
        self.assertEqual(settings["eevee_taa_render_samples"], 64)
        self.assertEqual(settings["view_transform"], "AgX")
        with self.assertRaisesRegex(ValueError, "No scene named"):
            run("get_render_settings", {"scene_name": "Missing"})

    def test_set_render_settings_updates_validated_fields(self):
        updated = run(
            "set_render_settings",
            {
                "resolution_x": 1280,
                "resolution_y": 720,
                "resolution_percentage": 50,
                "film_transparent": True,
                "file_format": "jpeg",
                "color_mode": "rgb",
                "filepath": "/tmp/out/",
            },
        )
        self.assertEqual(
            updated["changed"],
            [
                "resolution_x",
                "resolution_y",
                "resolution_percentage",
                "film_transparent",
                "file_format",
                "color_mode",
                "filepath",
            ],
        )
        self.assertEqual((updated["resolution_x"], updated["resolution_y"]), (1280, 720))
        self.assertEqual(updated["resolution_percentage"], 50)
        self.assertTrue(updated["film_transparent"])
        self.assertEqual(updated["file_format"], "JPEG")
        self.assertEqual(updated["color_mode"], "RGB")
        self.assertEqual(updated["filepath"], "/tmp/out/")

    def test_set_render_settings_maps_engine_names_and_samples(self):
        reset_addon_environment(version=(3, 6, 0))
        legacy = run("set_render_settings", {"engine": "EEVEE", "samples": 32})
        self.assertEqual(legacy["engine"], "BLENDER_EEVEE")
        self.assertEqual(legacy["eevee_taa_render_samples"], 32)
        self.assertEqual(legacy["changed"], ["engine", "samples"])

        cycles = run("set_render_settings", {"engine": "CYCLES", "samples": 256})
        self.assertEqual(cycles["engine"], "CYCLES")
        self.assertEqual(cycles["cycles_samples"], 256)
        self.assertEqual(cycles["eevee_taa_render_samples"], 32)
        self.assertEqual(cycles["changed"], ["engine", "samples"])

        reset_addon_environment(version=(4, 2, 0))
        modern = run("set_render_settings", {"engine": "eevee", "samples": 16})
        self.assertEqual(modern["engine"], "BLENDER_EEVEE_NEXT")
        self.assertEqual(modern["eevee_taa_render_samples"], 16)
        mapped = run("set_render_settings", {"engine": "BLENDER_EEVEE"})
        self.assertEqual(mapped["engine"], "BLENDER_EEVEE_NEXT")

    def test_set_render_settings_validation(self):
        cases = [
            ({}, "Provide at least one"),
            ({"engine": "POVRAY"}, "engine must be one of"),
            ({"resolution_x": 0}, "at least 1"),
            ({"resolution_y": 20000}, "at most 16384"),
            ({"resolution_percentage": 401}, "at most 400"),
            ({"file_format": "SVG"}, "file_format must be one of"),
            ({"color_mode": "CMYK"}, "color_mode must be one of"),
            ({"samples": 0}, "at least 1"),
            ({"file_format": 123}, "must be a string"),
            ({"film_transparent": "yes"}, "must be a boolean"),
        ]
        for params, expected in cases:
            with self.subTest(params=params):
                with self.assertRaisesRegex(ValueError, expected):
                    run("set_render_settings", params)
        self.assertEqual(run("get_render_settings")["resolution_x"], 1920)

        reset_addon_environment(version=(3, 6, 0))
        with patch.object(operations.ops_rendering, "_eevee_samples_setting", return_value=(None, None)):
            with self.assertRaisesRegex(ValueError, "does not support the samples setting"):
                run("set_render_settings", {"engine": "EEVEE", "samples": 8})
        scene = state.context.scene
        del scene.cycles
        with self.assertRaisesRegex(ValueError, "Cycles render settings are not available"):
            run("set_render_settings", {"engine": "CYCLES", "samples": 8})
        run("set_render_settings", {"engine": "BLENDER_WORKBENCH"})
        with self.assertRaisesRegex(ValueError, "does not support the samples setting"):
            run("set_render_settings", {"samples": 8})


class ScreenshotTests(unittest.TestCase):
    def setUp(self):
        reset_addon_environment()
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)

    def tearDown(self):
        state.bpy.app.background = False
        self.temporary_directory.cleanup()

    def test_capture_screenshot_writes_png_and_reports_dimensions(self):
        output = self.root / "viewport.png"
        result = run("capture_screenshot", {"output_path": str(output)})
        self.assertEqual(result["output_path"], str(output))
        self.assertEqual(result["format"], "PNG")
        self.assertEqual((result["width"], result["height"]), (1280, 720))
        data = output.read_bytes()
        self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertEqual(struct.unpack(">II", data[16:24]), (1280, 720))
        self.assertEqual(list(self.root.iterdir()), [output])

    def test_capture_screenshot_enforces_existing_path_and_overwrite(self):
        output = self.root / "viewport.png"
        output.write_bytes(b"existing")
        with self.assertRaisesRegex(FileExistsError, "overwrite=true"):
            run("capture_screenshot", {"output_path": str(output)})
        self.assertEqual(output.read_bytes(), b"existing")

        result = run("capture_screenshot", {"output_path": str(output), "overwrite": True})
        self.assertEqual(result["width"], 1280)
        self.assertTrue(output.read_bytes().startswith(b"\x89PNG"))

    def test_capture_screenshot_validation_and_failures(self):
        with self.assertRaisesRegex(ValueError, r"\.png"):
            run("capture_screenshot", {"output_path": str(self.root / "shot.jpg")})
        with self.assertRaisesRegex(ValueError, "directory does not exist"):
            run("capture_screenshot", {"output_path": str(self.root / "missing" / "shot.png")})
        with self.assertRaisesRegex(ValueError, "non-empty path"):
            run("capture_screenshot", {"output_path": "   "})
        with self.assertRaisesRegex(ValueError, "must be a boolean"):
            run("capture_screenshot", {"output_path": str(self.root / "shot.png"), "overwrite": "yes"})

        directory_named_png = self.root / "folder.png"
        directory_named_png.mkdir()
        with self.assertRaisesRegex(ValueError, "points to a directory"):
            run("capture_screenshot", {"output_path": str(directory_named_png)})

        state.bpy.app.background = True
        with self.assertRaisesRegex(RuntimeError, "interactive Blender window"):
            run("capture_screenshot", {"output_path": str(self.root / "shot.png")})
        state.bpy.app.background = False

        with patch.object(operations.ops_rendering.bpy.ops.screen, "screenshot", side_effect=RuntimeError("no window")):
            with self.assertRaisesRegex(RuntimeError, "could not capture a screenshot"):
                run("capture_screenshot", {"output_path": str(self.root / "shot.png")})

        with patch.object(operations.ops_rendering.bpy.ops.screen, "screenshot", return_value={"CANCELLED"}):
            with self.assertRaisesRegex(RuntimeError, "did not finish capturing"):
                run("capture_screenshot", {"output_path": str(self.root / "shot.png")})

        with patch.object(operations.ops_rendering.bpy.ops.screen, "screenshot", return_value={"FINISHED"}):
            with self.assertRaisesRegex(RuntimeError, "without creating the screenshot file"):
                run("capture_screenshot", {"output_path": str(self.root / "shot.png")})


class ProjectFileTests(unittest.TestCase):
    def setUp(self):
        reset_addon_environment()
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_get_file_info_reports_project_metadata(self):
        info = run("get_file_info")
        self.assertEqual(info["file_path"], "")
        self.assertFalse(info["is_saved"])
        self.assertFalse(info["is_dirty"])
        self.assertEqual(info["scene_count"], 1)
        self.assertEqual(info["blender_file_version"], [306, 0, 0])

        project = self.root / "scene.blend"
        project.write_bytes(b"blend data")
        state.data.filepath = str(project)
        state.data.is_saved = True
        state.data.is_dirty = True
        info = run("get_file_info")
        self.assertEqual(info["file_path"], str(project))
        self.assertTrue(info["is_saved"])
        self.assertTrue(info["is_dirty"])
        self.assertEqual(info["size_bytes"], len(b"blend data"))
        self.assertIn("modified_timestamp", info)

    def test_save_blend_file_as_new_and_overwrite_protection(self):
        target = self.root / "saved.blend"
        saved = run("save_blend_file", {"filepath": str(target)})
        self.assertEqual(saved["filepath"], str(target))
        self.assertTrue(saved["saved"])
        self.assertFalse(saved["copy"])
        self.assertEqual(saved["current_filepath"], str(target))
        self.assertTrue(target.is_file())
        self.assertEqual(state.data.filepath, str(target))

        existing = self.root / "existing.blend"
        existing.write_bytes(b"previous")
        with self.assertRaisesRegex(FileExistsError, "already exists"):
            run("save_blend_file", {"filepath": str(existing)})
        self.assertEqual(existing.read_bytes(), b"previous")
        overwritten = run("save_blend_file", {"filepath": str(existing), "overwrite": True})
        self.assertEqual(overwritten["filepath"], str(existing))
        self.assertEqual(existing.read_bytes(), b"fake blend file")

        # Saving the currently open path does not require overwrite.
        saved_again = run("save_blend_file", {"filepath": str(existing)})
        self.assertTrue(saved_again["saved"])

    def test_save_blend_file_copy_updates_disk_without_changing_current_path(self):
        current = self.root / "current.blend"
        copy_path = self.root / "copy.blend"
        state.data.filepath = str(current)
        current.write_bytes(b"current")
        copied = run("save_blend_file", {"filepath": str(copy_path), "copy": True})
        self.assertEqual(copied["filepath"], str(copy_path))
        self.assertTrue(copied["copy"])
        self.assertEqual(copied["current_filepath"], str(current))
        self.assertTrue(copy_path.is_file())

    def test_save_blend_file_current_path_and_validation(self):
        with self.assertRaisesRegex(ValueError, "has not been saved yet"):
            run("save_blend_file")
        with self.assertRaisesRegex(ValueError, "copy=true requires"):
            run("save_blend_file", {"copy": True})
        with self.assertRaisesRegex(ValueError, r"\.blend"):
            run("save_blend_file", {"filepath": str(self.root / "scene.txt")})
        with self.assertRaisesRegex(ValueError, "directory does not exist"):
            run("save_blend_file", {"filepath": str(self.root / "missing" / "scene.blend")})
        with self.assertRaisesRegex(ValueError, "non-empty path"):
            run("save_blend_file", {"filepath": ""})

        project = self.root / "open.blend"
        project.write_bytes(b"data")
        state.data.filepath = str(project)
        saved = run("save_blend_file")
        self.assertEqual(saved["filepath"], str(project))
        self.assertTrue(saved["saved"])
        self.assertEqual(project.read_bytes(), b"fake blend file")

        with patch.object(operations.ops_files.bpy.ops.wm, "save_as_mainfile", side_effect=RuntimeError("disk full")):
            with self.assertRaisesRegex(RuntimeError, "Could not save"):
                run("save_blend_file", {"filepath": str(self.root / "other.blend")})

    def test_open_blend_file_guards_and_success(self):
        project = self.root / "open.blend"
        project.write_bytes(b"data")
        opened = run("open_blend_file", {"filepath": str(project)})
        self.assertTrue(opened["opened"])
        self.assertEqual(opened["filepath"], str(project))
        self.assertEqual(opened["scene"], "Scene")
        self.assertEqual(opened["object_count"], 1)

        state.data.is_dirty = True
        with self.assertRaisesRegex(ValueError, "unsaved changes"):
            run("open_blend_file", {"filepath": str(project)})
        reopened = run("open_blend_file", {"filepath": str(project), "discard_unsaved": True, "load_ui": True})
        self.assertTrue(reopened["opened"])
        self.assertFalse(state.data.is_dirty)

        with self.assertRaisesRegex(ValueError, "does not exist"):
            run("open_blend_file", {"filepath": str(self.root / "missing.blend")})
        with self.assertRaisesRegex(ValueError, r"\.blend"):
            run("open_blend_file", {"filepath": str(project.with_suffix(".txt"))})
        with self.assertRaisesRegex(RuntimeError, "Could not open"):
            with patch.object(operations.ops_files.bpy.ops.wm, "open_mainfile", side_effect=RuntimeError("corrupt")):
                run("open_blend_file", {"filepath": str(project)})


class ImportExportTests(unittest.TestCase):
    def setUp(self):
        reset_addon_environment()
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_export_scene_supported_formats(self):
        expectations = [
            ("scene.glb", None, "glb"),
            ("scene.gltf", "gltf", "gltf"),
            ("scene.fbx", "fbx", "fbx"),
            ("scene.obj", "obj", "obj"),
            ("scene.usd", "usd", "usd"),
            ("scene.usda", None, "usda"),
        ]
        for filename, explicit_format, expected_format in expectations:
            with self.subTest(filename=filename):
                target = self.root / filename
                result = run(
                    "export_scene",
                    {"filepath": str(target), "format": explicit_format, "selected_only": True},
                )
                self.assertEqual(result["format"], expected_format)
                self.assertEqual(result["filepath"], str(target))
                self.assertTrue(result["selected_only"])
                self.assertTrue(target.is_file())
                self.assertEqual(result["size_bytes"], len(b"export"))

    def test_export_scene_validation_and_overwrite(self):
        target = self.root / "scene.glb"
        run("export_scene", {"filepath": str(target)})
        with self.assertRaisesRegex(FileExistsError, "overwrite=true"):
            run("export_scene", {"filepath": str(target)})
        target.write_bytes(b"old")
        result = run("export_scene", {"filepath": str(target), "overwrite": True})
        self.assertEqual(result["size_bytes"], len(b"export"))
        self.assertEqual(target.read_bytes(), b"export")

        cases = [
            ({"filepath": str(self.root / "scene.xyz")}, "must be one of"),
            ({"filepath": str(self.root / "scene.glb"), "format": "stl"}, "format must be one of"),
            ({"filepath": str(self.root / "scene.fbx"), "format": "glb"}, "extensions"),
            ({"filepath": str(self.root / "missing" / "scene.glb")}, "directory does not exist"),
            ({"filepath": ""}, "non-empty path"),
        ]
        for params, expected in cases:
            with self.subTest(params=params):
                with self.assertRaisesRegex(ValueError, expected):
                    run("export_scene", params)

        missing = self.root / "claimed.glb"
        with patch.object(operations.ops_files, "_export_operator", return_value={"FINISHED"}):
            with self.assertRaisesRegex(RuntimeError, "did not create the export file"):
                run("export_scene", {"filepath": str(missing)})
        with patch.object(operations.ops_files, "_export_operator", side_effect=RuntimeError("operator failed")):
            with self.assertRaisesRegex(RuntimeError, "Could not export scene"):
                run("export_scene", {"filepath": str(self.root / "failed.glb")})
        with patch.object(operations.ops_files, "_export_operator", return_value={"CANCELLED"}):
            with self.assertRaisesRegex(RuntimeError, "did not export"):
                run("export_scene", {"filepath": str(self.root / "cancelled.glb")})

    def test_export_scene_operator_fallbacks_for_obj(self):
        target = self.root / "scene.obj"
        original = operations.ops_files.bpy.ops.wm.obj_export

        def reject_selected_selection(filepath=None, **kwargs):
            if "export_selected_objects" in kwargs:
                raise TypeError("unexpected keyword argument 'export_selected_objects'")
            return original(filepath=filepath)

        with patch.object(operations.ops_files.bpy.ops.wm, "obj_export", side_effect=reject_selected_selection):
            result = run("export_scene", {"filepath": str(target), "selected_only": True})
        self.assertEqual(result["format"], "obj")
        self.assertTrue(target.is_file())

    def test_import_scene_formats_and_errors(self):
        gltf = self.root / "asset.gltf"
        gltf.write_text("{}", encoding="utf-8")
        result = run("import_scene", {"filepath": str(gltf)})
        self.assertEqual(result["format"], "gltf")
        self.assertEqual(result["imported_object_count"], 1)
        self.assertEqual(result["imported_objects"], ["Imported Object"])
        self.assertIsNotNone(state.data.objects.get("Imported Object"))

        fbx = self.root / "asset.fbx"
        fbx.write_bytes(b"fbx")
        fbx_result = run("import_scene", {"filepath": str(fbx), "format": "FBX"})
        self.assertEqual(fbx_result["format"], "fbx")

        with self.assertRaisesRegex(ValueError, "does not exist"):
            run("import_scene", {"filepath": str(self.root / "missing.glb")})
        with self.assertRaisesRegex(ValueError, "must be one of"):
            run("import_scene", {"filepath": str(gltf), "format": "stl"})
        with self.assertRaisesRegex(ValueError, "does not match format"):
            run("import_scene", {"filepath": str(gltf), "format": "obj"})

        with patch.object(operations.ops_files, "_import_operator", side_effect=RuntimeError("bad asset")):
            with self.assertRaisesRegex(RuntimeError, "Could not import scene"):
                run("import_scene", {"filepath": str(gltf)})
        with patch.object(operations.ops_files, "_import_operator", return_value={"CANCELLED"}):
            with self.assertRaisesRegex(RuntimeError, "did not import"):
                run("import_scene", {"filepath": str(gltf)})


if __name__ == "__main__":
    unittest.main()
