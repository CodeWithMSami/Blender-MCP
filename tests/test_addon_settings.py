"""Tests for shared server settings and add-on preference persistence."""

import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from addon_test_utils import reset_addon_environment
from blender_mcp.settings import DEFAULT_SETTINGS, load_settings


class ServerSettingsTests(unittest.TestCase):
    def test_defaults_are_safe(self):
        with patch("blender_mcp.settings.settings_path", return_value=Path("/missing/mcp-settings.json")):
            settings = load_settings()
        self.assertEqual(settings["host"], "127.0.0.1")
        self.assertEqual(settings["port"], 9876)
        self.assertFalse(settings["allow_python_execution"])
        self.assertFalse(settings["allow_background_python"])
        self.assertEqual(settings["auth_token"], "")
        self.assertEqual(settings["main_thread_timeout_seconds"], 25)

    def test_valid_values_are_loaded_and_invalid_values_ignored(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            settings_file = Path(temporary_directory) / "mcp-settings.json"
            settings_file.write_text(
                json.dumps({
                    "allow_python_execution": True,
                    "allow_background_python": "yes",
                    "host": "  127.0.0.2  ",
                    "port": 70000,
                    "auth_token": "z" * 32,
                    "connect_timeout_seconds": 0,
                    "response_timeout_seconds": 60,
                    "main_thread_timeout_seconds": 45,
                    "retry_attempts": 9,
                    "auto_run": False,
                }),
                encoding="utf-8",
            )
            with patch("blender_mcp.settings.settings_path", return_value=settings_file):
                settings = load_settings()
        self.assertTrue(settings["allow_python_execution"])
        self.assertFalse(settings["allow_background_python"])
        self.assertEqual(settings["host"], "127.0.0.2")
        self.assertEqual(settings["port"], DEFAULT_SETTINGS["port"])
        self.assertEqual(settings["auth_token"], "z" * 32)
        self.assertEqual(settings["connect_timeout_seconds"], DEFAULT_SETTINGS["connect_timeout_seconds"])
        self.assertEqual(settings["response_timeout_seconds"], 60)
        self.assertEqual(settings["main_thread_timeout_seconds"], 45)
        self.assertEqual(settings["retry_attempts"], DEFAULT_SETTINGS["retry_attempts"])
        self.assertFalse(settings["auto_run"])

    def test_invalid_json_and_token_lengths_fall_back(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            settings_file = Path(temporary_directory) / "mcp-settings.json"
            settings_file.write_text("{broken", encoding="utf-8")
            with patch("blender_mcp.settings.settings_path", return_value=settings_file):
                self.assertEqual(load_settings(), DEFAULT_SETTINGS)

            settings_file.write_text(json.dumps({"auth_token": "short"}), encoding="utf-8")
            with patch("blender_mcp.settings.settings_path", return_value=settings_file):
                self.assertEqual(load_settings()["auth_token"], "")


class AddonSettingsTests(unittest.TestCase):
    def setUp(self):
        self.state = reset_addon_environment(user_config="/tmp/fake-blender-config-test")
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.shared_dir = self.root / "blender_mcp_bridge"
        self.legacy_dir = self.root / "legacy" / "blender_mcp_bridge"
        self.legacy_dir.mkdir(parents=True)
        from blender_mcp_bridge import settings as addon_settings

        self.addon_settings = addon_settings
        self.dir_patch = patch.object(
            addon_settings, "_shared_settings_dir", side_effect=lambda: str(self.shared_dir)
        )
        self.dir_patch.start()
        self.user_resource_patch = patch.object(
            self.state.bpy.utils, "user_resource", side_effect=lambda _resource, _path="": str(self.root / "legacy")
        )
        self.user_resource_patch.start()

    def tearDown(self):
        self.user_resource_patch.stop()
        self.dir_patch.stop()
        self.temporary_directory.cleanup()

    def test_first_load_generates_token_and_writes_restricted_settings(self):
        loaded = self.addon_settings.load_settings()
        self.assertGreaterEqual(len(loaded["auth_token"]), 32)
        self.assertEqual(self.addon_settings.SETTINGS["auth_token"], loaded["auth_token"])
        settings_file = self.shared_dir / "mcp-settings.json"
        self.assertTrue(settings_file.is_file())
        saved = json.loads(settings_file.read_text(encoding="utf-8"))
        self.assertEqual(saved["auth_token"], loaded["auth_token"])
        self.assertFalse(saved["allow_python_execution"])
        self.assertEqual(stat.S_IMODE(os.stat(self.shared_dir).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.stat(settings_file).st_mode), 0o600)
        self.assertFalse((self.shared_dir / "mcp-settings.json.tmp").exists())

    def test_existing_token_and_preferences_are_preserved(self):
        self.shared_dir.mkdir(parents=True)
        (self.shared_dir / "mcp-settings.json").write_text(
            json.dumps({
                "auth_token": "t" * 40,
                "auto_run": False,
                "allow_python_execution": True,
                "port": 9999,
                "retry_attempts": 5,
                "main_thread_timeout_seconds": 50,
            }),
            encoding="utf-8",
        )
        loaded = self.addon_settings.load_settings()
        self.assertEqual(loaded["auth_token"], "t" * 40)
        self.assertFalse(loaded["auto_run"])
        self.assertTrue(loaded["allow_python_execution"])
        self.assertEqual(loaded["port"], 9999)
        self.assertEqual(loaded["retry_attempts"], 5)
        self.assertEqual(loaded["main_thread_timeout_seconds"], 50)

    def test_invalid_values_and_corrupt_json_fall_back_to_defaults(self):
        self.shared_dir.mkdir(parents=True)
        (self.shared_dir / "mcp-settings.json").write_text(
            json.dumps({
                "auto_run": "no",
                "host": "   ",
                "port": True,
                "auth_token": "short",
                "retry_attempts": 99,
                "allow_background_python": False,
            }),
            encoding="utf-8",
        )
        loaded = self.addon_settings.load_settings()
        self.assertTrue(loaded["auto_run"])
        self.assertEqual(loaded["host"], "127.0.0.1")
        self.assertEqual(loaded["port"], 9876)
        self.assertEqual(loaded["retry_attempts"], 1)
        self.assertFalse(loaded["allow_background_python"])
        self.assertGreaterEqual(len(loaded["auth_token"]), 32)

        (self.shared_dir / "mcp-settings.json").write_text("not json", encoding="utf-8")
        loaded = self.addon_settings.load_settings()
        self.assertGreaterEqual(len(loaded["auth_token"]), 32)
        saved = json.loads((self.shared_dir / "mcp-settings.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["auth_token"], loaded["auth_token"])

    def test_legacy_settings_file_is_migrated_to_shared_location(self):
        legacy_file = self.legacy_dir / "mcp-settings.json"
        legacy_file.write_text(
            json.dumps({"auth_token": "l" * 36, "auto_run": False, "port": 8123}),
            encoding="utf-8",
        )
        loaded = self.addon_settings.load_settings()
        self.assertEqual(loaded["auth_token"], "l" * 36)
        self.assertFalse(loaded["auto_run"])
        self.assertEqual(loaded["port"], 8123)
        migrated = json.loads((self.shared_dir / "mcp-settings.json").read_text(encoding="utf-8"))
        self.assertEqual(migrated["auth_token"], "l" * 36)
        self.assertFalse(migrated["auto_run"])

    def test_save_settings_without_path_is_noop(self):
        self.addon_settings.settings_path = ""
        self.addon_settings.save_settings()
        self.assertEqual(self.addon_settings.STATE["error"], "")

    def test_save_settings_reports_write_failure_without_leaving_temp_file(self):
        self.shared_dir.mkdir(parents=True)
        self.addon_settings.settings_path = str(self.shared_dir / "mcp-settings.json")
        with patch.object(self.addon_settings.os, "replace", side_effect=OSError("disk full")):
            self.addon_settings.save_settings()
        self.assertIn("disk full", self.addon_settings.STATE["error"])


if __name__ == "__main__":
    unittest.main()
