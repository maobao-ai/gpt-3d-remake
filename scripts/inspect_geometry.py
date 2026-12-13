"""Read evaluated surfaces and relative tracks. Run in background Blender, never saves a scene."""

import argparse
import json
import sys
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils.bvhtree import BVHTree


def surface(obj):
    mesh = obj.to_mesh()
    if mesh is None:
        raise ValueError(f"No evaluated geometry: {obj.name}")
    try:
        if not mesh.polygons:
            raise ValueError(f"No faces: {obj.name}")
        vertices = [obj.matrix_world @ v.co for v in mesh.vertices]
        mesh.calc_loop_triangles()
        tree = BVHTree.FromPolygons(
            vertices, [t.vertices[:] for t in mesh.loop_triangles], all_triangles=True
        )
        return tree, vertices
    finally:
        obj.to_mesh_clear()


def vertex_gap(vertices, tree):
    return min(tree.find_nearest(v)[3] for v in vertices)


def inspect(scene, pairs, start, end, substeps):
    if (
        not scene.frame_start <= start <= end <= scene.frame_end
        or substeps < 1
        or not pairs
    ):
        raise ValueError("Check frame range, substeps and pairs")
    previous = (scene.frame_current, scene.frame_subframe)
    results = []
    try:
        for step in range((end - start) * substeps + 1):
            frame, sub = divmod(step, substeps)
            scene.frame_set(start + frame, subframe=sub / substeps)
            graph = bpy.context.evaluated_depsgraph_get()
            cache = {}
            camera = scene.camera.evaluated_get(graph) if scene.camera else None
            for a, b in pairs:
                for name in (a, b):
                    if name not in cache:
                        obj = scene.objects[name].evaluated_get(graph)
                        cache[name] = (obj, *surface(obj))
                ob, ta, va = cache[a]
                support, tb, vb = cache[b]
                hits = ta.overlap(tb)
                loc = ob.matrix_world.translation
                point = (
                    world_to_camera_view(scene, camera, loc)
                    if camera and camera.data.type in ("PERSP", "ORTHO")
                    else None
                )
                results.append(
                    {
                        "frame": start + step / substeps,
                        "pair": [a, b],
                        "relative_origin": list(support.matrix_world.inverted() @ loc),
                        "projected_origin": list(point) if point is not None else None,
                        "surface_intersection": bool(hits),
                        "gap_upper_bound": 0.0
                        if hits
                        else min(vertex_gap(va, tb), vertex_gap(vb, ta)),
                    }
                )
    finally:
        scene.frame_set(previous[0], subframe=previous[1])
    return results


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--pair",
        action="append",
        nargs=2,
        required=True,
        metavar=("SUBJECT", "REFERENCE"),
    )
    ap.add_argument("--frames", type=int, nargs=2, required=True)
    ap.add_argument("--substeps", type=int, default=1)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    scene = bpy.context.scene
    samples = inspect(scene, args.pair, *args.frames, args.substeps)
    with args.out.open("x", encoding="utf8") as out:
        json.dump(
            {
                "scene": bpy.data.filepath,
                "unit_scale": scene.unit_settings.scale_length,
                "distance_units": "world Blender units",
                "samples": samples,
            },
            out,
            ensure_ascii=False,
            allow_nan=False,
        )
    print(
        "samples:",
        len(samples),
        "surface intersections:",
        sum(r["surface_intersection"] for r in samples),
    )
