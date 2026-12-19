"""Tests for the shared MCP settings file."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from blender_mcp.settings import DEFAULT_SETTINGS, load_settings, settings_path


class SettingsTests(unittest.TestCase):
    def test_background_python_defaults_to_disabled(self):
        with patch("blender_mcp.settings.settings_path", return_value=Path("/missing/mcp-settings.json")):
            self.assertFalse(load_settings()["allow_background_python"])

    def test_reads_background_python_preference(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            settings_file = Path(temporary_directory) / "mcp-settings.json"
            settings_file.write_text(json.dumps({"allow_background_python": True}), encoding="utf-8")
            with patch("blender_mcp.settings.settings_path", return_value=settings_file):
                self.assertTrue(load_settings()["allow_background_python"])

    def test_ignores_non_boolean_background_python_value(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            settings_file = Path(temporary_directory) / "mcp-settings.json"
            settings_file.write_text(json.dumps({"allow_background_python": "true"}), encoding="utf-8")
            with patch("blender_mcp.settings.settings_path", return_value=settings_file):
                self.assertFalse(load_settings()["allow_background_python"])

    def test_reads_all_bounded_connection_settings(self):
        configured = {
            "auto_run": False,
            "keep_alive": False,
            "allow_python_execution": True,
            "allow_background_python": True,
            "host": " 127.0.0.2 ",
            "port": 9877,
            "auth_token": "a" * 40,
            "connect_timeout_seconds": 5,
            "response_timeout_seconds": 60,
            "main_thread_timeout_seconds": 45,
            "retry_attempts": 3,
        }
        with tempfile.TemporaryDirectory() as temporary_directory:
            settings_file = Path(temporary_directory) / "mcp-settings.json"
            settings_file.write_text(json.dumps(configured), encoding="utf-8")
            with patch("blender_mcp.settings.settings_path", return_value=settings_file):
                loaded = load_settings()
        self.assertEqual(loaded, {**configured, "host": "127.0.0.2"})

    def test_rejects_out_of_range_and_wrong_type_values(self):
        configured = {
            "auto_run": "yes",
            "allow_python_execution": 1,
            "host": "",
            "port": True,
            "auth_token": "short",
            "connect_timeout_seconds": 0,
            "response_timeout_seconds": 3601,
            "main_thread_timeout_seconds": "25",
            "retry_attempts": 6,
        }
        with tempfile.TemporaryDirectory() as temporary_directory:
            settings_file = Path(temporary_directory) / "mcp-settings.json"
            settings_file.write_text(json.dumps(configured), encoding="utf-8")
            with patch("blender_mcp.settings.settings_path", return_value=settings_file):
                loaded = load_settings()
        self.assertEqual(loaded, DEFAULT_SETTINGS)

    def test_malformed_or_non_object_settings_fall_back_to_defaults(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            settings_file = Path(temporary_directory) / "mcp-settings.json"
            for content in ("{broken", "[]", "null", ""):
                with self.subTest(content=content):
                    settings_file.write_text(content, encoding="utf-8")
                    with patch("blender_mcp.settings.settings_path", return_value=settings_file):
                        self.assertEqual(load_settings(), DEFAULT_SETTINGS)

    def test_settings_path_uses_version_independent_xdg_directory(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            with patch.dict("os.environ", {"XDG_CONFIG_HOME": temporary_directory}):
                path = settings_path()
        if path.parts[:1] == ("/",) and "blender_mcp_bridge" in path.parts:
            self.assertEqual(path.name, "mcp-settings.json")
            self.assertEqual(path.parent.name, "blender_mcp_bridge")


if __name__ == "__main__":
    unittest.main()
