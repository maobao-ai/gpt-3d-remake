"""Save one complete UTF-8 image prompt without invoking a generator."""

import argparse
import re
import sys
from itertools import count
from pathlib import Path


def archive(project, asset, prompt):
    root = Path(project).resolve(strict=True)
    if not root.is_dir() or not re.fullmatch(r"[\w-]+", asset):
        raise ValueError("Use an existing project and a simple asset ID")
    if not prompt.strip():
        raise ValueError("Empty prompt")
    folder = (root / "prompts").resolve()
    if not folder.is_relative_to(root):
        raise ValueError("Archive must stay in the project")
    folder.mkdir(exist_ok=True)
    data = prompt.encode("utf-8")
    for version in count(1):
        path = folder / f"{asset}_v{version:02d}.txt"
        try:
            with path.open("xb") as file:
                file.write(data)
        except FileExistsError:
            continue
        if path.read_bytes() != data:
            raise OSError("Prompt verification failed")
        return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--asset", required=True)
    args = parser.parse_args()
    print(archive(args.project, args.asset, sys.stdin.buffer.read().decode("utf-8-sig")))
