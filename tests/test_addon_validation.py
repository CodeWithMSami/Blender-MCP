"""Tests for bounded JSON-safe add-on serialization."""

import math
import unittest

from blender_mcp_bridge.validation import json_safe


class BlenderSafeVector:
    def __iter__(self):
        return iter((0.1, 0.2, 0.3))

    def __len__(self):
        return 3


class AddonValidationTests(unittest.TestCase):
    def test_json_safe_converts_blender_vectors_to_lists(self):
        result = json_safe(BlenderSafeVector())
        self.assertEqual(result, [0.1, 0.2, 0.3])

    def test_json_safe_handles_nested_vectors_and_non_finite_numbers(self):
        result = json_safe({"color": BlenderSafeVector(), "nan": float("nan")})
        self.assertEqual(result["color"], [0.1, 0.2, 0.3])
        self.assertTrue(result["nan"] == "nan" or math.isnan(result["nan"]))


if __name__ == "__main__":
    unittest.main()
