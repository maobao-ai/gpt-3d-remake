"""Curated procedural preset library for stylized 3D remakes in Blender 4.x / 5.x.

Metadata helpers (`load_catalog`, `list_presets`, `get_preset`) work in standard
Python without `bpy`. Runtime appliers (`apply_material`, `apply_lighting`,
`apply_camera`, `apply_motion`) run inside Blender / Blender MCP and follow
locale-safe shader node lookup and Blender 4.x/5.x dual Action API rules.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Iterable

CATALOG_PATH = Path(__file__).resolve().with_name("catalog.json")
CATEGORIES = ("materials", "lighting", "cameras", "motions")


def load_catalog() -> dict[str, Any]:
    with CATALOG_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def list_presets(kind: str | None = None) -> dict[str, list[dict[str, Any]]]:
    data = load_catalog()
    if kind is not None:
        if kind not in CATEGORIES:
            raise ValueError(f"Unknown preset kind {kind!r}; expected one of {CATEGORIES}")
        return {kind: data[kind]}
    return {k: data[k] for k in CATEGORIES}


def get_preset(kind: str, preset_id: str) -> dict[str, Any]:
    if kind not in CATEGORIES:
        raise ValueError(f"Unknown preset kind {kind!r}; expected one of {CATEGORIES}")
    for item in load_catalog()[kind]:
        if item["id"] == preset_id:
            return item
    valid = [item["id"] for item in load_catalog()[kind]]
    raise KeyError(f"Unknown {kind} preset {preset_id!r}. Available: {', '.join(valid)}")


def hex_to_linear(hex_str: str) -> tuple[float, float, float, float]:
    h = hex_str.lstrip("#")
    if len(h) != 6:
        raise ValueError(f"Expected 6-digit hex color, got {hex_str!r}")
    srgb = [int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]

    def _to_lin(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return (_to_lin(srgb[0]), _to_lin(srgb[1]), _to_lin(srgb[2]), 1.0)


def _scale_linear_rgb(
    rgba: tuple[float, float, float, float], factor: float
) -> tuple[float, float, float, float]:
    return (
        max(0.0, min(1.0, rgba[0] * factor)),
        max(0.0, min(1.0, rgba[1] * factor)),
        max(0.0, min(1.0, rgba[2] * factor)),
        rgba[3],
    )


def _require_bpy():
    try:
        import bpy  # type: ignore
        from mathutils import Euler, Vector  # type: ignore
    except ImportError as exc:
        raise RuntimeError("This function must be executed inside Blender (bpy unavailable).") from exc
    return bpy, Vector, Euler


def _ensure_material_nodes(mat):
    if hasattr(mat, "use_nodes") and not mat.use_nodes:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (220, 0)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (560, 0)
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    return nt, bsdf, out


def _set_input(node, name: str, value: Any) -> bool:
    sock = node.inputs.get(name)
    if sock is None:
        return False
    try:
        sock.default_value = value
        return True
    except (TypeError, ValueError):
        return False


def _add_tex_coord_object(nt, x: int = -980, y: int = -120):
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (x, y)
    return tc


def apply_material(
    obj_or_name: Any = None,
    preset_id: str = "vinyl_matte_toy",
    *,
    color: str | tuple[float, float, float] | tuple[float, float, float, float] | None = None,
    material_name: str | None = None,
    slot_index: int | None = None,
    roughness_override: float | None = None,
):
    """Build a localized-safe procedural Blender material from the catalog and optionally assign it."""
    bpy, _, _ = _require_bpy()
    spec = get_preset("materials", preset_id)

    if color is None:
        base_rgba = hex_to_linear(spec["default_color"])
    elif isinstance(color, str):
        base_rgba = hex_to_linear(color)
    elif len(color) == 3:
        base_rgba = (float(color[0]), float(color[1]), float(color[2]), 1.0)
    else:
        base_rgba = tuple(float(v) for v in color[:4])  # type: ignore[assignment]

    mat_name = material_name or f"Preset_{preset_id}"
    mat = bpy.data.materials.get(mat_name) or bpy.data.materials.new(mat_name)
    nt, bsdf, _ = _ensure_material_nodes(mat)

    _set_input(bsdf, "Base Color", base_rgba)
    mat.diffuse_color = base_rgba

    for key, val in spec.get("bsdf", {}).items():
        if key == "Subsurface Radius" and isinstance(val, list):
            _set_input(bsdf, key, tuple(float(x) for x in val))
        else:
            _set_input(bsdf, key, val)

    if roughness_override is not None:
        _set_input(bsdf, "Roughness", float(roughness_override))

    # Grazing-angle volumetric glow so emissive orbs/lamps retain 3D depth instead of flat 2D discs
    if spec.get("emission_matches_base"):
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        lw.location = (-560, 260)
        _set_input(lw, "Blend", 0.45)

        col_mix = nt.nodes.new("ShaderNodeMix")
        col_mix.data_type = "RGBA"
        col_mix.location = (-200, 280)
        core_col = (
            min(1.0, base_rgba[0] * 0.55 + 0.45),
            min(1.0, base_rgba[1] * 0.55 + 0.45),
            min(1.0, base_rgba[2] * 0.55 + 0.45),
            1.0,
        )
        rim_col = _scale_linear_rgb(base_rgba, 0.72)
        col_mix.inputs[6].default_value = core_col
        col_mix.inputs[7].default_value = rim_col
        nt.links.new(lw.outputs["Facing"], col_mix.inputs[0])
        nt.links.new(col_mix.outputs[2], bsdf.inputs["Emission Color"])

        base_emit = float(spec.get("bsdf", {}).get("Emission Strength", 2.0))
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.location = (-200, 60)
        mr.inputs["From Min"].default_value = 0.0
        mr.inputs["From Max"].default_value = 1.0
        mr.inputs["To Min"].default_value = base_emit * 1.15
        mr.inputs["To Max"].default_value = base_emit * 0.42
        nt.links.new(lw.outputs["Facing"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], bsdf.inputs["Emission Strength"])

    # Grazing velvet rim brightening for flocked plush & felted wool
    if "velvet_rim" in spec:
        vcfg = spec["velvet_rim"]
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        lw.location = (-560, 280)
        _set_input(lw, "Blend", float(vcfg.get("blend", 0.35)))

        rim_mix = nt.nodes.new("ShaderNodeMix")
        rim_mix.data_type = "RGBA"
        rim_mix.location = (-180, 220)
        rim_col = (
            min(1.0, base_rgba[0] * float(vcfg.get("lift", 1.35)) + 0.06),
            min(1.0, base_rgba[1] * float(vcfg.get("lift", 1.35)) + 0.06),
            min(1.0, base_rgba[2] * float(vcfg.get("lift", 1.35)) + 0.06),
            1.0,
        )
        rim_mix.inputs[6].default_value = base_rgba
        rim_mix.inputs[7].default_value = rim_col
        nt.links.new(lw.outputs["Facing"], rim_mix.inputs[0])
        nt.links.new(rim_mix.outputs[2], bsdf.inputs["Base Color"])

    # Iridescent pearlescent / holographic grazing color shift
    if "iridescent" in spec:
        icfg = spec["iridescent"]
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        lw.location = (-680, 240)
        _set_input(lw, "Blend", float(icfg.get("blend", 0.45)))

        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.location = (-360, 240)
        ramp.color_ramp.interpolation = "B_SPLINE"
        stops = icfg["stops"]
        # Reuse existing 2 default elements, then add more if needed
        elems = ramp.color_ramp.elements
        while len(elems) < len(stops):
            elems.new(0.5)
        for elem, (pos, hx) in zip(elems, stops):
            elem.position = float(pos)
            elem.color = hex_to_linear(hx)
        nt.links.new(lw.outputs["Facing"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    # Subtle single-layer procedural noise bump
    if "bump" in spec:
        cfg = spec["bump"]
        tc = _add_tex_coord_object(nt)
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.location = (-560, -200)
        _set_input(noise, "Scale", float(cfg["scale"]))
        _set_input(noise, "Detail", float(cfg.get("detail", 4.0)))
        nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])

        bump = nt.nodes.new("ShaderNodeBump")
        bump.location = (-160, -220)
        _set_input(bump, "Strength", float(cfg["strength"]))
        _set_input(bump, "Distance", float(cfg.get("distance", 0.02)))
        nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    # Dual-frequency procedural bump (hand-sculpted clay / terracotta / felted wool)
    elif "dual_bump" in spec:
        cfg = spec["dual_bump"]
        tc = _add_tex_coord_object(nt)

        macro = nt.nodes.new("ShaderNodeTexNoise")
        macro.location = (-620, -100)
        _set_input(macro, "Scale", float(cfg["macro_scale"]))
        _set_input(macro, "Detail", 4.0)
        _set_input(macro, "Roughness", 0.58)
        nt.links.new(tc.outputs["Object"], macro.inputs["Vector"])

        micro = nt.nodes.new("ShaderNodeTexNoise")
        micro.location = (-620, -340)
        _set_input(micro, "Scale", float(cfg["micro_scale"]))
        _set_input(micro, "Detail", 10.0)
        _set_input(micro, "Roughness", 0.68)
        nt.links.new(tc.outputs["Object"], micro.inputs["Vector"])

        b_macro = nt.nodes.new("ShaderNodeBump")
        b_macro.location = (-340, -140)
        _set_input(b_macro, "Strength", float(cfg["macro_strength"]))
        _set_input(b_macro, "Distance", float(cfg.get("macro_distance", 0.045)))
        nt.links.new(macro.outputs["Fac"], b_macro.inputs["Height"])

        b_micro = nt.nodes.new("ShaderNodeBump")
        b_micro.location = (-100, -240)
        _set_input(b_micro, "Strength", float(cfg["micro_strength"]))
        _set_input(b_micro, "Distance", float(cfg.get("micro_distance", 0.018)))
        nt.links.new(micro.outputs["Fac"], b_micro.inputs["Height"])
        nt.links.new(b_macro.outputs["Normal"], b_micro.inputs["Normal"])
        nt.links.new(b_micro.outputs["Normal"], bsdf.inputs["Normal"])

        # Optional subtle organic tonal mottling (e.g. terracotta / sculpted clay)
        if cfg.get("color_variation", 0.0) > 0.0 and "velvet_rim" not in spec:
            cv = float(cfg["color_variation"])
            cmix = nt.nodes.new("ShaderNodeMix")
            cmix.data_type = "RGBA"
            cmix.location = (-140, 140)
            cmix.inputs[6].default_value = _scale_linear_rgb(base_rgba, 1.0 - cv)
            cmix.inputs[7].default_value = _scale_linear_rgb(base_rgba, 1.0 + cv)
            nt.links.new(macro.outputs["Fac"], cmix.inputs[0])
            nt.links.new(cmix.outputs[2], bsdf.inputs["Base Color"])

    # Organic cathedral wood grain (stretched 3D rings + turbulent distortion, no barcode stripes)
    elif "wood_grain" in spec:
        cfg = spec["wood_grain"]
        tc = _add_tex_coord_object(nt)
        mapping = nt.nodes.new("ShaderNodeMapping")
        mapping.location = (-780, 40)
        _set_input(mapping, "Scale", (2.4, 2.4, 0.32))
        _set_input(mapping, "Rotation", (0.18, 0.28, 0.0))
        nt.links.new(tc.outputs["Object"], mapping.inputs["Vector"])

        wave = nt.nodes.new("ShaderNodeTexWave")
        wave.location = (-520, 40)
        wave.wave_type = "RINGS"
        wave.rings_direction = "Z"
        wave.wave_profile = "SIN"
        _set_input(wave, "Scale", float(cfg["scale"]))
        _set_input(wave, "Distortion", float(cfg["distortion"]))
        _set_input(wave, "Detail", 6.0)
        _set_input(wave, "Detail Scale", 1.8)
        _set_input(wave, "Detail Roughness", 0.62)
        nt.links.new(mapping.outputs["Vector"], wave.inputs["Vector"])

        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.location = (-180, 120)
        dark_factor = max(0.35, 1.0 - float(cfg["color_mix"]) * 1.45)
        mix.inputs[6].default_value = base_rgba
        mix.inputs[7].default_value = _scale_linear_rgb(base_rgba, dark_factor)
        nt.links.new(wave.outputs["Fac"], mix.inputs[0])
        nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])

        bump = nt.nodes.new("ShaderNodeBump")
        bump.location = (-180, -180)
        _set_input(bump, "Strength", float(cfg["bump_strength"]))
        _set_input(bump, "Distance", 0.015)
        nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    # Procedural knit / denim weave pattern (brick + fine fiber noise)
    elif "weave" in spec:
        cfg = spec["weave"]
        tc = _add_tex_coord_object(nt)

        brick = nt.nodes.new("ShaderNodeTexBrick")
        brick.location = (-560, 40)
        _set_input(brick, "Scale", float(cfg["scale"]) * 0.55)
        _set_input(brick, "Mortar Size", 0.08)
        _set_input(brick, "Mortar Smooth", 0.45)
        _set_input(brick, "Brick Width", 0.36)
        _set_input(brick, "Row Height", 0.18)
        _set_input(brick, "Color1", _scale_linear_rgb(base_rgba, 1.0 - float(cfg["color_variation"])))
        _set_input(brick, "Color2", _scale_linear_rgb(base_rgba, 1.0 + float(cfg["color_variation"])))
        _set_input(brick, "Mortar", _scale_linear_rgb(base_rgba, 0.72))
        nt.links.new(tc.outputs["UV"], brick.inputs["Vector"])
        nt.links.new(brick.outputs["Color"], bsdf.inputs["Base Color"])

        fiber = nt.nodes.new("ShaderNodeTexNoise")
        fiber.location = (-560, -240)
        _set_input(fiber, "Scale", float(cfg["scale"]) * 6.0)
        _set_input(fiber, "Detail", 6.0)
        nt.links.new(tc.outputs["Object"], fiber.inputs["Vector"])

        math_mix = nt.nodes.new("ShaderNodeMath")
        math_mix.operation = "MULTIPLY_ADD"
        math_mix.location = (-340, -180)
        math_mix.inputs[1].default_value = 0.7
        nt.links.new(brick.outputs["Fac"], math_mix.inputs[0])
        nt.links.new(fiber.outputs["Fac"], math_mix.inputs[2])

        bump = nt.nodes.new("ShaderNodeBump")
        bump.location = (-120, -180)
        _set_input(bump, "Strength", float(cfg["bump_strength"]))
        _set_input(bump, "Distance", 0.015)
        nt.links.new(math_mix.outputs["Value"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    # Angular multi-color mineral stone chips (authentic terrazzo, zero round polka dots)
    elif "terrazzo" in spec:
        cfg = spec["terrazzo"]
        tc = _add_tex_coord_object(nt)

        # Distort Voronoi coordinates slightly with Noise for jagged angular stone shards
        warp_noise = nt.nodes.new("ShaderNodeTexNoise")
        warp_noise.location = (-780, -80)
        _set_input(warp_noise, "Scale", 10.0)
        _set_input(warp_noise, "Detail", 4.0)
        nt.links.new(tc.outputs["Object"], warp_noise.inputs["Vector"])

        vec_mix = nt.nodes.new("ShaderNodeMix")
        vec_mix.data_type = "VECTOR"
        vec_mix.location = (-580, 40)
        vec_mix.inputs[0].default_value = 0.14
        nt.links.new(tc.outputs["Object"], vec_mix.inputs[4])
        nt.links.new(warp_noise.outputs["Color"], vec_mix.inputs[5])

        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.location = (-400, 80)
        vor.feature = "F1"
        _set_input(vor, "Scale", float(cfg["scale"]))
        _set_input(vor, "Randomness", 0.95)
        nt.links.new(vec_mix.outputs[1], vor.inputs["Vector"])

        # Use Voronoi cell Color (each angular polygon cell gets a flat random value) through CONSTANT ramp
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        sep.location = (-220, 120)
        nt.links.new(vor.outputs["Color"], sep.inputs["Color"])

        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.location = (-40, 160)
        ramp.color_ramp.interpolation = "CONSTANT"
        chips = cfg["chips"]
        # 65% base stone + 3 distinct angular chip colors across cell ID space
        elems = ramp.color_ramp.elements
        elems[0].position = 0.0
        elems[0].color = base_rgba
        elems[1].position = 0.62
        elems[1].color = hex_to_linear(chips[0])
        if len(chips) > 1:
            e2 = elems.new(0.76)
            e2.color = hex_to_linear(chips[1])
        if len(chips) > 2:
            e3 = elems.new(0.89)
            e3.color = hex_to_linear(chips[2])
        nt.links.new(sep.outputs["Red"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

        bump = nt.nodes.new("ShaderNodeBump")
        bump.location = (-60, -180)
        _set_input(bump, "Strength", float(cfg.get("bump_strength", 0.03)))
        _set_input(bump, "Distance", 0.008)
        nt.links.new(sep.outputs["Green"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    # Organic porous cork bark (warped cellular bark granules + fibrous pits, no round spots)
    elif "cork" in spec:
        cfg = spec["cork"]
        tc = _add_tex_coord_object(nt)

        warp = nt.nodes.new("ShaderNodeTexNoise")
        warp.location = (-780, 0)
        _set_input(warp, "Scale", 18.0)
        _set_input(warp, "Detail", 8.0)
        _set_input(warp, "Roughness", 0.72)
        nt.links.new(tc.outputs["Object"], warp.inputs["Vector"])

        vmix = nt.nodes.new("ShaderNodeMix")
        vmix.data_type = "VECTOR"
        vmix.location = (-580, 40)
        vmix.inputs[0].default_value = 0.28
        nt.links.new(tc.outputs["Object"], vmix.inputs[4])
        nt.links.new(warp.outputs["Color"], vmix.inputs[5])

        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.location = (-400, 80)
        vor.feature = "DISTANCE_TO_EDGE"
        _set_input(vor, "Scale", float(cfg["scale"]))
        nt.links.new(vmix.outputs[1], vor.inputs["Vector"])

        # Combine cellular edge crevices with fibrous grain
        grain = nt.nodes.new("ShaderNodeTexNoise")
        grain.location = (-400, -180)
        _set_input(grain, "Scale", float(cfg["scale"]) * 2.2)
        _set_input(grain, "Detail", 10.0)
        _set_input(grain, "Roughness", 0.75)
        nt.links.new(vmix.outputs[1], grain.inputs["Vector"])

        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.location = (-120, 140)
        elems = ramp.color_ramp.elements
        elems[0].position = 0.04
        elems[0].color = hex_to_linear(cfg["crevice_color"])
        elems[1].position = 0.34
        elems[1].color = base_rgba
        e_hi = elems.new(0.82)
        e_hi.color = _scale_linear_rgb(base_rgba, 1.24)
        nt.links.new(vor.outputs["Distance"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

        m_bump = nt.nodes.new("ShaderNodeMath")
        m_bump.operation = "MULTIPLY_ADD"
        m_bump.location = (-200, -160)
        m_bump.inputs[1].default_value = 0.65
        nt.links.new(vor.outputs["Distance"], m_bump.inputs[0])
        nt.links.new(grain.outputs["Fac"], m_bump.inputs[2])

        bump = nt.nodes.new("ShaderNodeBump")
        bump.location = (0, -180)
        _set_input(bump, "Strength", float(cfg.get("bump_strength", 0.32)))
        _set_input(bump, "Distance", 0.025)
        nt.links.new(m_bump.outputs["Value"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    # Cellular micro-dimples (citrus / stylized fruit peel)
    elif "dimple" in spec:
        cfg = spec["dimple"]
        tc = _add_tex_coord_object(nt)

        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.location = (-560, -180)
        vor.feature = "SMOOTH_F1"
        _set_input(vor, "Scale", float(cfg["scale"]))
        nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])

        bump = nt.nodes.new("ShaderNodeBump")
        bump.location = (-140, -180)
        bump.invert = True
        _set_input(bump, "Strength", float(cfg["strength"]))
        _set_input(bump, "Distance", 0.015)
        nt.links.new(vor.outputs["Distance"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    # Assign material if an object or object name was given
    if obj_or_name is not None:
        obj = bpy.data.objects.get(obj_or_name) if isinstance(obj_or_name, str) else obj_or_name
        if obj is None:
            raise KeyError(f"Blender object {obj_or_name!r} not found.")
        if not hasattr(obj, "data") or not hasattr(obj.data, "materials"):
            raise TypeError(f"Object {obj.name!r} does not support material slots.")
        if slot_index is None:
            if len(obj.data.materials) == 0:
                obj.data.materials.append(mat)
            else:
                obj.data.materials[0] = mat
        else:
            while len(obj.data.materials) <= slot_index:
                obj.data.materials.append(None)
            obj.data.materials[slot_index] = mat

    return mat


def _point_at(obj, target_vec):
    direction = target_vec - obj.location
    if direction.length < 1e-6:
        return
    obj.rotation_mode = "XYZ"
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def _configure_world(scene, world_hex: str, strength: float):
    bpy, _, _ = _require_bpy()
    if scene.world is None:
        scene.world = bpy.data.worlds.new("PresetWorld")
    world = scene.world
    if hasattr(world, "use_nodes") and not world.use_nodes:
        world.use_nodes = True
    nt = world.node_tree
    bg = next((n for n in nt.nodes if n.type == "BACKGROUND"), None)
    out = next((n for n in nt.nodes if n.type == "OUTPUT_WORLD"), None)
    if bg is None:
        bg = nt.nodes.new("ShaderNodeBackground")
    if out is None:
        out = nt.nodes.new("ShaderNodeOutputWorld")
    if not any(l.from_node == bg and l.to_node == out for l in nt.links):
        nt.links.new(bg.outputs[0], out.inputs[0])
    bg.inputs[0].default_value = hex_to_linear(world_hex)
    bg.inputs[1].default_value = float(strength)


def apply_lighting(
    preset_id: str = "blindbox_studio_softbox",
    *,
    target: tuple[float, float, float] = (0.0, 0.0, 0.8),
    scale: float = 1.0,
    energy_scale: float = 1.0,
    replace_previous_presets: bool = True,
    collection_name: str = "Preset_Lighting",
):
    """Create a complete stylized lighting rig and world setup aimed at `target`."""
    bpy, Vector, _ = _require_bpy()
    spec = get_preset("lighting", preset_id)
    scene = bpy.context.scene
    target_vec = Vector(target)

    if replace_previous_presets:
        old_col = bpy.data.collections.get(collection_name)
        if old_col is not None:
            for obj in list(old_col.objects):
                bpy.data.objects.remove(obj, do_unlink=True)

    col = bpy.data.collections.get(collection_name)
    if col is None:
        col = bpy.data.collections.new(collection_name)
        scene.collection.children.link(col)

    created = []
    for lcfg in spec["lights"]:
        ldata = bpy.data.lights.new(name=f"{preset_id}_{lcfg['name']}", type=lcfg["type"])
        rgba = hex_to_linear(lcfg["color"])
        ldata.color = rgba[:3]
        if lcfg["type"] == "SUN":
            ldata.energy = float(lcfg["energy"]) * float(energy_scale)
            ldata.angle = float(lcfg.get("angle", 0.08))
        else:
            ldata.energy = float(lcfg["energy"]) * float(energy_scale) * (float(scale) ** 2)
        if lcfg["type"] == "AREA":
            ldata.shape = lcfg.get("shape", "RECTANGLE")
            ldata.size = float(lcfg.get("size", 2.0)) * float(scale)
            if ldata.shape == "RECTANGLE" and "size_y" in lcfg:
                ldata.size_y = float(lcfg["size_y"]) * float(scale)
        elif lcfg["type"] == "SPOT":
            ldata.spot_size = float(lcfg.get("spot_size", 0.7))
            ldata.spot_blend = float(lcfg.get("spot_blend", 0.4))
            ldata.shadow_soft_size = float(lcfg.get("shadow_soft_size", 0.3)) * float(scale)

        lobj = bpy.data.objects.new(name=ldata.name, object_data=ldata)
        offset = Vector(lcfg["location"]) * float(scale)
        lobj.location = target_vec + offset - Vector((0.0, 0.0, 0.8 * float(scale)))
        _point_at(lobj, target_vec)
        col.objects.link(lobj)
        created.append(lobj)

    _configure_world(scene, spec["world_color"], spec["world_strength"])
    for vt in ("AgX", "Filmic", "Standard"):
        try:
            scene.view_settings.view_transform = vt
            break
        except TypeError:
            continue
    scene.view_settings.exposure = float(spec.get("exposure", 0.0))
    return created


def apply_camera(
    preset_id: str = "shorts_vertical_hero",
    *,
    name: str | None = None,
    target: tuple[float, float, float] | None = None,
    location: tuple[float, float, float] | None = None,
    set_active: bool = True,
    apply_resolution: bool = True,
):
    """Create or update a framing camera with lens and DoF settings from the catalog."""
    bpy, Vector, _ = _require_bpy()
    spec = get_preset("cameras", preset_id)
    scene = bpy.context.scene

    cam_name = name or f"Cam_{preset_id}"
    cam_obj = bpy.data.objects.get(cam_name)
    if cam_obj is None or cam_obj.type != "CAMERA":
        cam_data = bpy.data.cameras.new(cam_name)
        cam_obj = bpy.data.objects.new(cam_name, cam_data)
        scene.collection.objects.link(cam_obj)
    else:
        cam_data = cam_obj.data

    loc_vec = Vector(location if location is not None else spec["location"])
    tgt_vec = Vector(target if target is not None else spec["target"])
    cam_obj.location = loc_vec
    _point_at(cam_obj, tgt_vec)

    cam_data.lens = float(spec["lens_mm"])
    cam_data.clip_start = 0.05
    cam_data.clip_end = 200.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_distance = max(0.1, (tgt_vec - loc_vec).length)
    cam_data.dof.aperture_fstop = float(spec["dof_fstop"])

    if apply_resolution:
        scene.render.resolution_x = int(spec["resolution"][0])
        scene.render.resolution_y = int(spec["resolution"][1])
        scene.render.resolution_percentage = 100

    if set_active:
        scene.camera = cam_obj
    return cam_obj


def _iter_action_fcurves(action) -> Iterable[Any]:
    """Yield FCurves across both Blender 4.x (`action.fcurves`) and Blender 5.x layered actions."""
    if action is None:
        return []
    if hasattr(action, "fcurves"):
        return list(action.fcurves)
    result = []
    if hasattr(action, "layers"):
        for layer in action.layers:
            for strip in getattr(layer, "strips", ()):
                for bag in getattr(strip, "channelbags", ()):
                    result.extend(bag.fcurves)
    return result


def _set_interpolation_in_range(obj, start_frame: int, end_frame: int, interp: str = "BEZIER"):
    anim = getattr(obj, "animation_data", None)
    if anim is None or anim.action is None:
        return
    for fc in _iter_action_fcurves(anim.action):
        for kp in fc.keyframe_points:
            f = kp.co.x
            if start_frame - 0.1 <= f <= end_frame + 0.1:
                kp.interpolation = interp
                if interp == "BEZIER":
                    kp.handle_left_type = "AUTO_CLAMPED"
                    kp.handle_right_type = "AUTO_CLAMPED"


def apply_motion(
    obj_or_name: Any,
    preset_id: str,
    *,
    start_frame: int = 1,
    duration_frames: int | None = None,
    intensity: float | None = None,
    axis: str | None = None,
) -> dict[str, Any]:
    """Apply a procedural stylized motion preset relative to the object's current transform."""
    bpy, Vector, Euler = _require_bpy()
    spec = get_preset("motions", preset_id)
    obj = bpy.data.objects.get(obj_or_name) if isinstance(obj_or_name, str) else obj_or_name
    if obj is None:
        raise KeyError(f"Blender object {obj_or_name!r} not found.")

    dur = max(4, int(duration_frames if duration_frames is not None else spec["default_duration_frames"]))
    amp = float(intensity if intensity is not None else spec["default_intensity"])
    ax = (axis or spec.get("default_axis", "Z")).upper()
    axis_idx = {"X": 0, "Y": 1, "Z": 2}.get(ax, 2)

    obj.rotation_mode = "XYZ"
    base_loc = Vector(obj.location)
    base_rot = Euler(obj.rotation_euler, "XYZ")
    base_scl = Vector(obj.scale)

    def _kf(offset_frac: float, *, dloc=(0.0, 0.0, 0.0), drot=(0.0, 0.0, 0.0), smul=(1.0, 1.0, 1.0)):
        frame = int(round(start_frame + dur * offset_frac))
        obj.location = Vector((base_loc.x + dloc[0], base_loc.y + dloc[1], base_loc.z + dloc[2]))
        obj.rotation_euler = Euler(
            (base_rot.x + drot[0], base_rot.y + drot[1], base_rot.z + drot[2]), "XYZ"
        )
        obj.scale = Vector((base_scl.x * smul[0], base_scl.y * smul[1], base_scl.z * smul[2]))
        obj.keyframe_insert("location", frame=frame)
        obj.keyframe_insert("rotation_euler", frame=frame)
        obj.keyframe_insert("scale", frame=frame)
        return frame

    def _vol_scale(z_scale: float) -> tuple[float, float, float]:
        z_clamped = max(0.35, z_scale)
        xy = 1.0 / math.sqrt(z_clamped)
        return (xy, xy, z_clamped)

    frames_written = []
    if preset_id == "squash_and_stretch":
        frames_written = [
            _kf(0.00, smul=(1.0, 1.0, 1.0)),
            _kf(0.22, smul=_vol_scale(1.0 - amp)),
            _kf(0.50, smul=_vol_scale(1.0 + amp * 1.15)),
            _kf(0.78, smul=_vol_scale(1.0 - amp * 0.28)),
            _kf(1.00, smul=(1.0, 1.0, 1.0)),
        ]
    elif preset_id == "inertia_rebound":
        for frac, coeff in [
            (0.00, 0.0),
            (0.18, 1.0),
            (0.42, -0.45),
            (0.64, 0.22),
            (0.82, -0.09),
            (1.00, 0.0),
        ]:
            drot = [0.0, 0.0, 0.0]
            drot[axis_idx] = amp * coeff
            frames_written.append(_kf(frac, drot=tuple(drot)))
    elif preset_id == "anticipation_pop":
        frames_written = [
            _kf(0.00),
            _kf(0.22, dloc=(0.0, 0.0, -amp * 0.14), smul=_vol_scale(1.0 - min(0.32, amp * 0.55))),
            _kf(0.55, dloc=(0.0, 0.0, amp), smul=_vol_scale(1.0 + min(0.35, amp * 0.5))),
            _kf(0.80, dloc=(0.0, 0.0, 0.0), smul=_vol_scale(1.0 - min(0.22, amp * 0.35))),
            _kf(1.00),
        ]
    elif preset_id == "jelly_wobble":
        for frac, coeff in [
            (0.00, 0.0),
            (0.16, 1.0),
            (0.36, -0.62),
            (0.56, 0.36),
            (0.74, -0.18),
            (0.88, 0.08),
            (1.00, 0.0),
        ]:
            frames_written.append(
                _kf(frac, drot=(0.0, amp * 0.8 * coeff, 0.0), smul=_vol_scale(1.0 + amp * 0.5 * coeff))
            )
    elif preset_id == "idle_breath_loop":
        frames_written = [
            _kf(0.00, smul=(1.0, 1.0, 1.0)),
            _kf(0.50, dloc=(0.0, 0.0, amp * 0.25), smul=_vol_scale(1.0 + amp)),
            _kf(1.00, smul=(1.0, 1.0, 1.0)),
        ]
    elif preset_id == "chibi_walk_bounce":
        for frac, hop, roll in [
            (0.00, 0.0, 0.0),
            (0.25, amp, amp * 0.75),
            (0.50, 0.0, 0.0),
            (0.75, amp, -amp * 0.75),
            (1.00, 0.0, 0.0),
        ]:
            frames_written.append(
                _kf(frac, dloc=(0.0, 0.0, hop), drot=(0.0, roll, 0.0), smul=_vol_scale(1.0 + hop * 0.45))
            )
    elif preset_id == "startle_hop":
        frames_written = [
            _kf(0.00),
            _kf(0.15, dloc=(0.0, 0.0, amp), smul=_vol_scale(1.0 + min(0.3, amp * 0.6))),
            _kf(0.45, dloc=(0.0, 0.0, amp * 1.04), smul=_vol_scale(1.0 + min(0.18, amp * 0.3))),
            _kf(0.78, dloc=(0.0, 0.0, 0.0), smul=_vol_scale(1.0 - min(0.24, amp * 0.45))),
            _kf(1.00),
        ]
    elif preset_id == "comedic_hold":
        frames_written = [_kf(0.00), _kf(1.00)]
    elif preset_id == "head_tilt_sympathy":
        frames_written = [
            _kf(0.00),
            _kf(0.45, drot=(amp * 0.85, amp * 0.55, 0.0)),
            _kf(0.82, drot=(amp * 0.92, amp * 0.60, 0.0)),
            _kf(1.00, drot=(amp * 0.88, amp * 0.56, 0.0)),
        ]
    elif preset_id == "impact_camera_shake":
        steps = 8
        for i in range(steps + 1):
            frac = i / steps
            decay = (1.0 - frac) ** 1.6
            sign = 1.0 if i % 2 == 0 else -1.0
            dx = 0.0 if i in (0, steps) else amp * decay * sign * 0.75
            dz = 0.0 if i in (0, steps) else amp * decay * (-sign)
            ry = 0.0 if i in (0, steps) else amp * 0.25 * decay * sign
            frames_written.append(_kf(frac, dloc=(dx, 0.0, dz), drot=(0.0, ry, 0.0)))
    else:
        raise KeyError(f"Unsupported motion preset {preset_id!r}")

    end_frame = start_frame + dur
    interp = "CONSTANT" if preset_id == "comedic_hold" else "BEZIER"
    _set_interpolation_in_range(obj, start_frame, end_frame, interp=interp)

    # Restore object transform to start_frame cleanly
    obj.location = base_loc
    obj.rotation_euler = base_rot
    obj.scale = base_scl

    return {
        "preset_id": preset_id,
        "object": obj.name,
        "start_frame": start_frame,
        "end_frame": end_frame,
        "keyframes": sorted(set(frames_written)),
    }
