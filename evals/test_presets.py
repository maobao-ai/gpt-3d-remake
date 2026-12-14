import json
import subprocess
import sys
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
if str(SKILL_DIR) not in sys.path:
    sys.path.insert(0, str(SKILL_DIR))

from presets import CATEGORIES, get_preset, hex_to_linear, list_presets, load_catalog


class PresetsCatalogTests(unittest.TestCase):
    def test_expected_counts_and_unique_ids(self):
        data = load_catalog()
        self.assertEqual(len(data["materials"]), 50)
        self.assertEqual(len(data["lighting"]), 6)
        self.assertEqual(len(data["cameras"]), 4)
        self.assertEqual(len(data["motions"]), 10)
        for cat in CATEGORIES:
            ids = [item["id"] for item in data[cat]]
            self.assertEqual(len(ids), len(set(ids)), f"Duplicate IDs in {cat}")
            for item in data[cat]:
                self.assertTrue(item["name_zh"].strip())
                self.assertTrue(item["name_en"].strip())
                self.assertTrue(item["description"].strip())

    def test_material_colors_and_lookup(self):
        for mat in list_presets("materials")["materials"]:
            rgba = hex_to_linear(mat["default_color"])
            self.assertEqual(len(rgba), 4)
            self.assertTrue(all(0.0 <= c <= 1.0 for c in rgba))
            fetched = get_preset("materials", mat["id"])
            self.assertEqual(fetched["id"], mat["id"])

    def test_unknown_lookup_raises(self):
        with self.assertRaises(KeyError):
            get_preset("materials", "nonexistent_material_xyz")
        with self.assertRaises(ValueError):
            list_presets("invalid_kind")

    def test_cli_outputs_valid_json(self):
        cli = SKILL_DIR / "scripts" / "presets_cli.py"
        out = subprocess.check_output([sys.executable, str(cli), "--json"], text=True, encoding="utf-8")
        parsed = json.loads(out)
        self.assertEqual(len(parsed["materials"]), 50)
        self.assertEqual(len(parsed["lighting"]), 6)
        self.assertEqual(len(parsed["cameras"]), 4)
        self.assertEqual(len(parsed["motions"]), 10)

        single = subprocess.check_output(
            [sys.executable, str(cli), "--id", "vinyl_matte_toy"], text=True, encoding="utf-8"
        )
        single_parsed = json.loads(single)
        self.assertEqual(single_parsed["kind"], "materials")
        self.assertEqual(single_parsed["preset"]["id"], "vinyl_matte_toy")


if __name__ == "__main__":
    unittest.main()
