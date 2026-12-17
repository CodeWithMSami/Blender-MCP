"""Tests for the shared MCP settings file."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from blender_mcp.settings import load_settings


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


if __name__ == "__main__":
    unittest.main()
