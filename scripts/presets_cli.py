#!/usr/bin/env python3
"""Zero-dependency CLI to inspect the built-in stylized Blender preset library."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
if str(SKILL_ROOT) not in sys.path:
    sys.path.insert(0, str(SKILL_ROOT))

from presets import CATEGORIES, get_preset, list_presets


def main() -> int:
    parser = argparse.ArgumentParser(description="Browse gpt-3d-remake curated preset library.")
    parser.add_argument(
        "--kind",
        choices=CATEGORIES,
        help="Filter by preset category (materials, lighting, cameras, motions).",
    )
    parser.add_argument("--id", dest="preset_id", help="Show full JSON definition for a specific preset ID.")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")
    args = parser.parse_args()

    if args.preset_id:
        if not args.kind:
            # Search across all categories
            for cat, items in list_presets().items():
                for item in items:
                    if item["id"] == args.preset_id:
                        print(json.dumps({"kind": cat, "preset": item}, ensure_ascii=False, indent=2))
                        return 0
            parser.error(f"Preset ID {args.preset_id!r} not found in any category.")
        item = get_preset(args.kind, args.preset_id)
        print(json.dumps({"kind": args.kind, "preset": item}, ensure_ascii=False, indent=2))
        return 0

    groups = list_presets(args.kind)
    if args.as_json:
        print(json.dumps(groups, ensure_ascii=False, indent=2))
        return 0

    total = sum(len(v) for v in groups.values())
    print(f"Curated Stylized Preset Library ({total} presets)")
    for cat, items in groups.items():
        print(f"\n[{cat}] ({len(items)})")
        for item in items:
            print(f"  - {item['id']:<26} {item['name_zh']} / {item['name_en']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
