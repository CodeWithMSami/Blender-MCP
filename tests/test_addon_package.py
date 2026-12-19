"""Package-integrity tests for Blender 3 legacy and Blender 4 extension archives."""

import subprocess
import sys
import unittest
from pathlib import Path
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts" / "build_addons.py"


class AddonPackageTests(unittest.TestCase):
    def test_build_script_builds_expected_addon_layout_and_modules(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPTS)],
            cwd=str(ROOT),
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertIn("Built", result.stdout)

        legacy = ROOT / "dist" / "blender_mcp_bridge-0.6.1-blender-3.zip"
        extension = ROOT / "dist" / "blender_mcp_bridge-0.6.1-blender-4.zip"
        self.assertTrue(legacy.is_file())
        self.assertTrue(extension.is_file())

        for archive, prefix in ((legacy, "blender_mcp_bridge/"), (extension, "")):
            with ZipFile(archive) as package:
                names = set(package.namelist())
                required = {
                    "__init__.py",
                    "operations.py",
                    "protocol.py",
                    "settings.py",
                    "ops_geometry.py",
                    "ops_materials.py",
                    "ops_animation.py",
                    "ops_files.py",
                    "ops_rendering.py",
                    "compat.py",
                }
                prefixed = {name[len(prefix):] for name in names if name.startswith(prefix)}
                actual = prefixed if prefix else names
                self.assertTrue(required <= actual)
                self.assertFalse(any("__pycache__" in name for name in names))
                protocol_name = prefix + "protocol.py"
                protocol = package.read(protocol_name).decode("utf-8")
                self.assertIn("def verify_token", protocol)
                init = package.read(prefix + "__init__.py").decode("utf-8")
                self.assertNotIn("from .protocol import decode_request", init)
                self.assertIn("from . import protocol as addon_protocol", init)


if __name__ == "__main__":
    unittest.main()
