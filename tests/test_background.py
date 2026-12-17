"""Focused tests for launching and bounding background Blender jobs."""

import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from blender_mcp import background
from blender_mcp.background import (
    BackgroundBlenderError,
    execute_background_code,
    get_blendfile_summary,
)


class _FakeProcess:
    def __init__(
        self,
        result_path: Path | None = None,
        timeout: bool = False,
        stdout: bytes = b"background log\n",
        stderr: bytes = b"",
    ):
        self.stdout = io.BytesIO(stdout)
        self.stderr = io.BytesIO(stderr)
        self.returncode = None
        self.timeout = timeout
        if result_path is not None:
            result_path.write_text(
                '{"blender_version":"test-version","result":{"ok":true}}',
                encoding="utf-8",
            )

    def wait(self, timeout=None):
        if self.timeout and timeout is not None:
            raise subprocess.TimeoutExpired("fake-blender", timeout)
        if self.returncode is None:
            self.returncode = 0
        return self.returncode

    def poll(self):
        return self.returncode

    def kill(self):
        self.returncode = -9


class BackgroundExecutionTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.blend_file = self.root / "scene.blend"
        self.blend_file.write_bytes(b"test blend placeholder")
        self.background_python = patch.object(background, "load_settings", return_value={"allow_background_python": True})
        self.background_python.start()

    def tearDown(self):
        self.background_python.stop()
        self.temporary_directory.cleanup()

    def _fake_blender(self) -> Path:
        executable = self.root / "fake_blender"
        executable.write_text("mock executable", encoding="utf-8")
        return executable

    def test_returns_structured_result_and_bounded_logs(self):
        executable = self._fake_blender()

        def launch(command, **_kwargs):
            self.assertIn("--background", command)
            self.assertIn("--factory-startup", command)
            self.assertIn("--disable-autoexec", command)
            self.assertIn("--python-exit-code", command)
            self.assertIn("--python", command)
            return _FakeProcess(result_path=Path(command[-2]))

        with patch.object(background.subprocess, "Popen", side_effect=launch):
            response = execute_background_code(
                str(self.blend_file), "result = {'ok': True}", str(executable), timeout_seconds=5
            )

        self.assertEqual(response["blender_version"], "test-version")
        self.assertEqual(response["result"], {"ok": True})
        self.assertEqual(response["stdout"], "background log\n")
        self.assertFalse(response["saved_automatically"])

    def test_timeout_stops_background_process(self):
        executable = self._fake_blender()

        with patch.object(background.subprocess, "Popen", return_value=_FakeProcess(timeout=True)):
            with self.assertRaisesRegex(BackgroundBlenderError, "exceeded 1 seconds"):
                execute_background_code(
                    str(self.blend_file), "result = None", str(executable), timeout_seconds=1
                )

    def test_truncates_large_process_output(self):
        executable = self._fake_blender()

        def launch(command, **_kwargs):
            return _FakeProcess(result_path=Path(command[-2]), stdout=b"x" * 150_000)

        with patch.object(background.subprocess, "Popen", side_effect=launch):
            response = execute_background_code(
                str(self.blend_file), "result = None", str(executable), timeout_seconds=5
            )

        self.assertTrue(response["stdout_truncated"])
        self.assertEqual(len(response["stdout"]), background.MAX_OUTPUT_CHARS)

    def test_rejects_non_blend_file(self):
        text_file = self.root / "scene.txt"
        text_file.write_text("not a blend file", encoding="utf-8")

        with self.assertRaisesRegex(ValueError, r"\.blend file"):
            execute_background_code(str(text_file), "result = None", "blender")

    def test_rejects_code_over_limit(self):
        with self.assertRaisesRegex(ValueError, "100000-byte limit"):
            execute_background_code(str(self.blend_file), "x" * 100_001, "blender")

    def test_background_runner_script_is_valid_python(self):
        compile(background._RUNNER_TEMPLATE, "<background-runner>", "exec")

    def test_background_python_requires_settings_opt_in(self):
        executable = self._fake_blender()
        with patch.object(background, "load_settings", return_value={"allow_background_python": False}):
            with self.assertRaisesRegex(PermissionError, "Allow background Python"):
                execute_background_code(str(self.blend_file), "result = None", str(executable))

    def test_read_only_summary_does_not_require_python_opt_in(self):
        executable = self._fake_blender()

        def launch(command, **_kwargs):
            result_path = Path(command[-2])
            result_path.write_text(
                '{"blender_version":"test-version","result":{"object_count":2}}',
                encoding="utf-8",
            )
            return _FakeProcess()

        with patch.object(background, "load_settings", return_value={"allow_background_python": False}):
            with patch.object(background.subprocess, "Popen", side_effect=launch):
                summary = get_blendfile_summary(str(self.blend_file), str(executable))

        self.assertEqual(summary["summary"], {"object_count": 2})


if __name__ == "__main__":
    unittest.main()
