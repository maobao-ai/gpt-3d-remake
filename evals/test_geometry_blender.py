"""Run in a fresh background Blender process with factory startup only."""

import runpy
from pathlib import Path


def main():
    import bpy

    if not bpy.app.background or bpy.data.filepath:
        raise RuntimeError("Use background --factory-startup without a project")
    scene = bpy.context.scene
    inspect = runpy.run_path(
        str(Path(__file__).resolve().parents[1] / "scripts/inspect_geometry.py")
    )["inspect"]
    bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 0))
    base = bpy.context.object
    bpy.ops.mesh.primitive_cube_add(size=1, location=(-3, 0.8, 0))
    moving = bpy.context.object
    moving.keyframe_insert("location", frame=1)
    moving.location.x = 3
    moving.keyframe_insert("location", frame=2)
    scene.frame_set(9)
    rows = inspect(scene, [(moving.name, base.name)], 1, 2, 2)
    assert [r["surface_intersection"] for r in rows] == [False, True, False], rows
    assert abs(rows[0]["gap_upper_bound"] - 1.5) < 1e-5
    assert scene.frame_current == 9
    print("PASS: subframe crossing, gap and timeline restoration")


if __name__ == "__main__":
    main()
