"""Tests for safe render request validation and background job setup."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from blender_mcp import rendering


class _FakeRender:
    def __init__(self, *, camera=True, write_output=True):
        self.render = SimpleNamespace(
            engine="CYCLES",
            resolution_x=1920,
            resolution_y=1080,
            resolution_percentage=100,
            filepath="",
            use_file_extension=True,
            image_settings=SimpleNamespace(file_format="JPEG"),
        )
        self.cycles = SimpleNamespace(samples=128)
        self.scene = SimpleNamespace(
            camera=object() if camera else None,
            render=self.render,
            cycles=self.cycles,
        )
        self.ops = SimpleNamespace(render=SimpleNamespace(render=self._render))
        self.write_output = write_output
        self.progress = []

    @property
    def bpy_module(self):
        return SimpleNamespace(context=SimpleNamespace(scene=self.scene), ops=self.ops)

    def _render(self, write_still=False):
        if self.write_output:
            Path(self.render.filepath).write_bytes(b"fake png data")
        return {"FINISHED"}

    def progress_callback(self, fraction, message=""):
        self.progress.append((fraction, message))


class RenderingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.blend = self.root / "scene.blend"
        self.blend.write_bytes(b"test")
        self.blender = self.root / "blender"
        self.blender.write_text("test executable", encoding="utf-8")
        self.output = self.root / "render.png"

    def tearDown(self):
        self.tmp.cleanup()

    def test_output_must_be_png_in_existing_directory(self):
        with self.assertRaisesRegex(ValueError, r"\.png"):
            rendering._output_file(str(self.root / "render.jpg"), False)
        with self.assertRaisesRegex(ValueError, "directory does not exist"):
            rendering._output_file(str(self.root / "missing" / "render.png"), False)

    def test_existing_output_requires_explicit_overwrite(self):
        self.output.write_bytes(b"existing")
        with self.assertRaisesRegex(FileExistsError, "overwrite=true"):
            rendering._output_file(str(self.output), False)
        self.assertEqual(rendering._output_file(str(self.output), True), self.output)

    def test_thumbnail_dimensions_are_bounded_integers(self):
        for invalid in (True, 0, 63, 2049, 512.0):
            with self.subTest(value=invalid):
                with patch.object(rendering.background_jobs, "start", return_value={"job_id": "x"}):
                    with self.assertRaisesRegex(ValueError, "max_dimension"):
                        rendering.start_thumbnail_render(
                            str(self.blend), str(self.output), str(self.blender), max_dimension=invalid
                        )

    def test_render_job_uses_fixed_code_without_python_opt_in(self):
        with patch.object(rendering.background_jobs, "start", return_value={"job_id": "job-1", "state": "running"}) as start:
            result = rendering.start_thumbnail_render(
                str(self.blend), str(self.output), str(self.blender), max_dimension=128
            )

        self.assertEqual(result["job_id"], "job-1")
        self.assertEqual(result["output_path"], str(self.output))
        args, kwargs = start.call_args
        self.assertFalse(kwargs["_require_opt_in"])
        self.assertEqual(args[0], str(self.blend))
        compile(args[1], "<render-job>", "exec")
        self.assertIn("max_dimension", args[1])
        self.assertIn("os.link", args[1])

    def test_fixed_render_script_reports_missing_camera_and_keeps_png_output(self):
        source = rendering._render_code(self.output, False, None)
        compile(source, "<render-job>", "exec")
        self.assertIn("has no active scene camera", source)
        self.assertIn('file_format = "PNG"', source)
        self.assertIn('"thumbnail": options["max_dimension"] is not None', source)

    def test_output_path_validation_rejects_empty_boolean_and_directory(self):
        with self.assertRaisesRegex(ValueError, "non-empty path"):
            rendering._output_file("   ", False)
        with self.assertRaisesRegex(ValueError, "boolean"):
            rendering._output_file(str(self.output), "yes")
        directory = self.root / "folder.png"
        directory.mkdir()
        with self.assertRaisesRegex(ValueError, "points to a directory"):
            rendering._output_file(str(directory), False)

    def test_viewport_render_delegates_with_full_scene_settings(self):
        with patch.object(
            rendering.background_jobs,
            "start",
            return_value={"job_id": "render-1", "state": "running"},
        ) as start:
            result = rendering.start_viewport_render(
                str(self.blend), str(self.output), str(self.blender), 90, True
            )
        self.assertEqual(result["job_id"], "render-1")
        self.assertEqual(result["output_path"], str(self.output))
        self.assertFalse(result["thumbnail"])
        start.assert_called_once()
        args, kwargs = start.call_args
        self.assertEqual(args[0], str(self.blend))
        self.assertEqual(args[2], str(self.blender))
        self.assertEqual(args[3], 90)
        self.assertFalse(kwargs["_require_opt_in"])
        compile(args[1], "<render-job>", "exec")
        self.assertIn('"max_dimension":null', args[1])

    def _execute_script(self, output_path, overwrite, max_dimension, fake):
        source = rendering._render_code(output_path, overwrite, max_dimension)
        namespace = {"bpy": fake.bpy_module, "mcp_progress": fake.progress_callback}
        exec(compile(source, "<render-job>", "exec"), namespace, namespace)
        return namespace.get("result")

    def test_render_script_writes_png_and_reports_effective_dimensions(self):
        fake = _FakeRender()
        result = self._execute_script(self.output, False, None, fake)

        self.assertEqual(self.output.read_bytes(), b"fake png data")
        self.assertEqual(list(self.root.glob("*.tmp.png")), [])
        self.assertEqual(result, {
            "output_path": str(self.output),
            "width": 1920,
            "height": 1080,
            "format": "PNG",
            "thumbnail": False,
            "saved_automatically": False,
        })
        self.assertEqual(fake.render.image_settings.file_format, "PNG")
        self.assertFalse(fake.render.use_file_extension)
        self.assertEqual([item[0] for item in fake.progress], [0.05, 0.9])

    def test_render_script_protects_existing_output_and_replaces_when_allowed(self):
        self.output.write_bytes(b"old image")
        fake = _FakeRender()
        with self.assertRaisesRegex(FileExistsError, "refusing to overwrite"):
            self._execute_script(self.output, False, None, fake)
        self.assertEqual(self.output.read_bytes(), b"old image")

        fake = _FakeRender()
        result = self._execute_script(self.output, True, None, fake)
        self.assertEqual(self.output.read_bytes(), b"fake png data")
        self.assertEqual(result["width"], 1920)

    def test_render_script_validates_camera_and_render_output(self):
        fake = _FakeRender(camera=False)
        with self.assertRaisesRegex(RuntimeError, "no active scene camera"):
            self._execute_script(self.output, False, None, fake)

        fake = _FakeRender(write_output=False)
        with self.assertRaisesRegex(RuntimeError, "without creating the render output"):
            self._execute_script(self.output, False, None, fake)
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.root.glob("*.tmp.png")), [])

    def test_thumbnail_script_scales_dimensions_and_caps_cycles_samples(self):
        fake = _FakeRender()
        result = self._execute_script(self.output, False, 512, fake)
        self.assertEqual((fake.render.resolution_x, fake.render.resolution_y), (512, 288))
        self.assertEqual(fake.render.resolution_percentage, 100)
        self.assertEqual(fake.cycles.samples, 16)
        self.assertEqual(result["width"], 512)
        self.assertEqual(result["height"], 288)
        self.assertTrue(result["thumbnail"])

        fake = _FakeRender()
        fake.render.resolution_percentage = 50
        result = self._execute_script(self.output, True, 2048, fake)
        self.assertEqual((result["width"], result["height"]), (960, 540))
        self.assertEqual(fake.cycles.samples, 16)
        self.assertTrue(result["thumbnail"])


if __name__ == "__main__":
    unittest.main()
