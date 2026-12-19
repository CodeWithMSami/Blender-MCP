"""Tests for safe render request validation and background job setup."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from blender_mcp import rendering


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


if __name__ == "__main__":
    unittest.main()
