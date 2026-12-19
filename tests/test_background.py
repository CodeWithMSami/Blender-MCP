"""Focused tests for launching and bounding background Blender jobs."""

import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from blender_mcp import background
from blender_mcp.background import (
    BackgroundBlenderError,
    execute_background_code,
    get_blendfile_diagnostics,
    get_blendfile_summary,
)


class _FakeProcess:
    def __init__(
        self,
        result_path: Path | None = None,
        timeout: bool = False,
        stdout: bytes = b"background log\n",
        stderr: bytes = b"",
        result_text: str = '{"blender_version":"test-version","result":{"ok":true}}',
        exit_code: int = 0,
    ):
        self.stdout = io.BytesIO(stdout)
        self.stderr = io.BytesIO(stderr)
        self.returncode = None
        self.timeout = timeout
        self.exit_code = exit_code
        if result_path is not None:
            result_path.write_text(result_text, encoding="utf-8")

    def wait(self, timeout=None):
        if self.timeout and timeout is not None:
            raise subprocess.TimeoutExpired("fake-blender", timeout)
        if self.returncode is None:
            self.returncode = self.exit_code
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

    def test_read_only_diagnostics_wraps_result_and_uses_fixed_script(self):
        with patch.object(
            background,
            "execute_background_code",
            return_value={
                "blend_file": str(self.blend_file),
                "blender_version": "test-version",
                "result": {"missing_files": [], "counts": {"missing_files": 0}},
            },
        ) as execute:
            diagnostics = get_blendfile_diagnostics(str(self.blend_file), "/opt/blender")

        self.assertEqual(diagnostics["blend_file"], str(self.blend_file))
        self.assertEqual(diagnostics["blender_version"], "test-version")
        self.assertEqual(diagnostics["diagnostics"]["missing_files"], [])
        execute.assert_called_once()
        kwargs = execute.call_args.kwargs
        self.assertFalse(kwargs["_require_opt_in"])
        self.assertEqual(kwargs["timeout_seconds"], 120)
        compile(kwargs["code"], "<diagnostics-script>", "exec")

    def test_rejects_empty_code_and_multibyte_code_over_limit(self):
        with self.assertRaisesRegex(ValueError, "non-empty Python string"):
            execute_background_code(str(self.blend_file), "   ", "blender")
        with self.assertRaisesRegex(ValueError, "100000-byte limit"):
            execute_background_code(str(self.blend_file), "é" * 50_001, "blender")

    def test_rejects_missing_blend_file_and_invalid_timeout(self):
        with self.assertRaisesRegex(ValueError, "does not exist"):
            execute_background_code(str(self.root / "missing.blend"), "result = 1", "blender")
        for invalid in (True, 0, 3601, 1.5, "5"):
            with self.subTest(timeout=invalid):
                with self.assertRaisesRegex(ValueError, "timeout_seconds"):
                    background._timeout(invalid)

    def test_executable_resolution_from_argument_environment_and_path(self):
        executable = self._fake_blender()
        self.assertEqual(background._resolve_blender_executable(str(executable)), str(executable.resolve()))

        with patch.dict(background.os.environ, {"BLENDER_EXECUTABLE": str(executable)}):
            self.assertEqual(background._resolve_blender_executable(None), str(executable.resolve()))

        with patch.dict(background.os.environ, {}, clear=True):
            with patch.object(background.shutil, "which", return_value="/usr/bin/blender") as which:
                self.assertEqual(background._resolve_blender_executable(None), "/usr/bin/blender")
            which.assert_called_once_with("blender")
            with patch.object(background.shutil, "which", return_value=None):
                with self.assertRaisesRegex(ValueError, "was not found"):
                    background._resolve_blender_executable(None)
        with self.assertRaisesRegex(ValueError, "was not found"):
            background._resolve_blender_executable(str(self.root / "missing-blender"))

    def test_reports_nonzero_exit_missing_output_and_malformed_output(self):
        executable = self._fake_blender()

        def nonzero(command, **_kwargs):
            return _FakeProcess(
                result_path=Path(command[-2]),
                stderr=b"fatal blender error\n",
                exit_code=3,
            )

        with patch.object(background.subprocess, "Popen", side_effect=nonzero):
            with self.assertRaisesRegex(BackgroundBlenderError, r"status 3[\s\S]*fatal blender error"):
                execute_background_code(str(self.blend_file), "result = 1", str(executable))

        with patch.object(background.subprocess, "Popen", return_value=_FakeProcess()):
            with self.assertRaisesRegex(BackgroundBlenderError, "without returning structured output"):
                execute_background_code(str(self.blend_file), "result = 1", str(executable))

        def malformed(command, **_kwargs):
            return _FakeProcess(result_path=Path(command[-2]), result_text="{not json")

        with patch.object(background.subprocess, "Popen", side_effect=malformed):
            with self.assertRaisesRegex(BackgroundBlenderError, "malformed structured output"):
                execute_background_code(str(self.blend_file), "result = 1", str(executable))

    def test_process_launch_failure_and_process_callback(self):
        executable = self._fake_blender()
        with patch.object(background.subprocess, "Popen", side_effect=OSError("permission denied")):
            with self.assertRaisesRegex(BackgroundBlenderError, "Could not start Blender"):
                execute_background_code(str(self.blend_file), "result = 1", str(executable))

        started = []

        def launch(command, **_kwargs):
            return _FakeProcess(result_path=Path(command[-2]))

        with patch.object(background.subprocess, "Popen", side_effect=launch):
            response = execute_background_code(
                str(self.blend_file),
                "result = 1",
                str(executable),
                _process_started=started.append,
            )
        self.assertEqual(response["result"], {"ok": True})
        self.assertEqual(len(started), 1)
        self.assertIsInstance(started[0], _FakeProcess)

    def _runnable_fake_blender(self) -> Path:
        executable = self.root / "runnable_blender"
        executable.write_text(
            f"#!{sys.executable}\n"
            "import runpy, sys\n"
            "args = sys.argv[1:]\n"
            "idx = args.index('--python') + 1\n"
            "runner = args[idx]\n"
            "sep = args.index('--', idx)\n"
            "sys.argv = [runner, '--'] + args[sep + 1:]\n"
            "runpy.run_path(runner, run_name='__main__')\n",
            encoding="utf-8",
        )
        executable.chmod(0o755)
        (self.root / "bpy.py").write_text(
            'from types import SimpleNamespace\napp = SimpleNamespace(version_string="4.2.0-fake")\n',
            encoding="utf-8",
        )
        return executable

    def test_runner_end_to_end_captures_result_logs_and_progress(self):
        executable = self._runnable_fake_blender()
        progress = self.root / "progress.json"
        response = execute_background_code(
            str(self.blend_file),
            (
                "import sys\n"
                "print('hello stdout')\n"
                "print('hello stderr', file=sys.stderr)\n"
                "mcp_progress(0.25, 'quarter')\n"
                "result = {'ok': True, 'not_finite': float('nan')}\n"
            ),
            str(executable),
            timeout_seconds=15,
            _progress_path=str(progress),
        )
        self.assertEqual(response["blender_version"], "4.2.0-fake")
        self.assertEqual(response["result"], {"ok": True, "not_finite": "nan"})
        self.assertEqual(response["stdout"], "hello stdout\n")
        self.assertEqual(response["stderr"], "hello stderr\n")
        self.assertFalse(response["stdout_truncated"])
        self.assertFalse(response["stderr_truncated"])
        self.assertFalse(response["saved_automatically"])
        self.assertEqual(
            json.loads(progress.read_text(encoding="utf-8")),
            {"progress": 0.25, "message": "quarter"},
        )

    def test_runner_end_to_end_reports_traceback_and_nonzero_exit(self):
        executable = self._runnable_fake_blender()
        with self.assertRaisesRegex(BackgroundBlenderError, r"status 1[\s\S]*ValueError: boom"):
            execute_background_code(
                str(self.blend_file),
                "raise ValueError('boom')",
                str(executable),
                timeout_seconds=15,
            )

    def test_bounded_capture_tracks_truncation(self):
        capture = background._BoundedCapture(5)
        capture.drain(io.BytesIO(b"abc"))
        self.assertFalse(capture.truncated)
        capture.drain(io.BytesIO(b"def"))
        self.assertTrue(capture.truncated)
        self.assertEqual(capture.text(), "abcde")


if __name__ == "__main__":
    unittest.main()
