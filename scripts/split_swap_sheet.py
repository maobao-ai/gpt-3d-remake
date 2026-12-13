#!/usr/bin/env python3
"""
Split one or more single-character side-by-side comparison images
(1 image = 1 character: Left = Original, Right = New IP)
into clean standalone original and new-IP reference images using ffmpeg.

Zero external Python dependencies.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path


def run_cmd(cmd: list[str]) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stderr}")
    return proc


def probe_dimensions(img_path: Path) -> tuple[int, int]:
    res = run_cmd([
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height",
        "-of", "csv=s=x:p=0",
        str(img_path),
    ])
    w_str, h_str = res.stdout.strip().splitlines()[0].split("x")
    return int(w_str), int(h_str)


def crop_region(src: Path, dst: Path, w: int, h: int, x: int, y: int) -> None:
    run_cmd([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(src),
        "-vf", f"crop={w}:{h}:{x}:{y}",
        "-frames:v", "1",
        str(dst),
    ])


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Crop 1-character-per-image comparison sheets (Left=Original, Right=New IP) into clean solo images."
    )
    parser.add_argument(
        "--images",
        nargs="+",
        required=True,
        help="One or more absolute paths to single-character comparison images (1 image per character)",
    )
    parser.add_argument("--out-dir", required=True, help="Output directory for cropped images (e.g. out\\chars)")
    parser.add_argument(
        "--ids",
        default="",
        help="Optional comma-separated character IDs matching --images order (default: CHAR_A,CHAR_B,...)",
    )
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    ids = [x.strip() for x in args.ids.split(",") if x.strip()]
    while len(ids) < len(args.images):
        ids.append(f"CHAR_{chr(ord('A') + len(ids))}")

    results = []
    for img_str, cid in zip(args.images, ids):
        img_path = Path(img_str)
        if not img_path.exists():
            print(f"ERROR: Image not found: {img_path}", file=sys.stderr)
            return 1

        width, height = probe_dimensions(img_path)
        half_w = width // 2

        orig_dst = out_dir / f"{cid}_orig.png"
        new_dst = out_dir / f"{cid}_new.png"
        crop_region(img_path, orig_dst, half_w, height, 0, 0)
        crop_region(img_path, new_dst, width - half_w, height, half_w, 0)

        results.append({
            "id": cid,
            "source_sheet": str(img_path.resolve()),
            "source_dimensions": f"{width}x{height}",
            "original_crop": str(orig_dst.resolve()),
            "new_ip_crop": str(new_dst.resolve()),
        })

    print(json.dumps({
        "status": "ok",
        "count": len(results),
        "pairs": results,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
