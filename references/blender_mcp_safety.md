# Blender MCP Safety & `bpy` Production Cheat Sheet

Use these patterns in every `execute_blender_code` call to avoid crashes across localized (e.g. Chinese) Blender 4.x / 5.x installations.

## 1. Localized-Safe Shader Node Lookup (CRITICAL)

Never use `nodes["Principled BSDF"]` or `nodes["Material Output"]` — Blender localizes default node names when the UI is in Chinese or other languages. Always look up by `.type`:

```python
import bpy

def get_or_create_principled(mat_name):
    mat = bpy.data.materials.get(mat_name) or bpy.data.materials.new(mat_name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
    if bsdf is None:
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    if out is None:
        out = nt.nodes.new("ShaderNodeOutputMaterial")
    if not any(l.from_node == bsdf and l.to_node == out for l in nt.links):
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat, bsdf
```

For this shader, set rendered color via its linked BSDF input (`bsdf.inputs["Base Color"].default_value = (r, g, b, 1.0)`), not just `mat.diffuse_color` (viewport only). Convert sRGB hex to linear RGB before assigning to `Base Color`:

```python
def hex_to_linear(hex_str):
    h = hex_str.lstrip("#")
    srgb = [int(h[i:i+2], 16) / 255.0 for i in (0, 2, 4)]
    def to_lin(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return tuple(to_lin(c) for c in srgb) + (1.0,)
```

## 2. Safe Render Engine & File Format Selection

Never hardcode enum strings blindly; inspect valid identifiers or catch `TypeError`:

```python
scene = bpy.context.scene
for candidate in ("CYCLES", "BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
    try:
        scene.render.engine = candidate
        break
    except TypeError:
        continue

valid_formats = [i.identifier for i in bpy.types.RenderSettings.bl_rna.properties["file_format"].enum_items]
```

Choose an available engine that supports the required materials, lighting and motion. Benchmark representative frames for noise, temporal stability, detail and cost before selecting samples and denoising. Do not silently substitute an engine in an existing project.

## 3. Exact Camera Cut Switching via Timeline Markers

For hard cuts, bind cameras at the observed transition frames. Preserve continuous camera moves and blended transitions separately.

```python
def bind_camera_marker(scene, name, frame, cam_obj):
    m = scene.timeline_markers.new(name, frame=frame)
    m.camera = cam_obj
```

## 4. Coordinate spaces and motion

Estimate relative motion in a stable local frame. Determine the actual pivot, axis, translation, scale and permitted degrees of freedom from the motion. Check parent transforms and constraint spaces before adding keys. Test a small movement against the source from the shot camera and an independent view. Verify both sides of any change in control, including interpolation between keys.

## 5. Evaluated geometry

Choose rigid transforms, articulation, deformation or simulation from the observed shape changes. Inspect the evaluated mesh after constraints, modifiers and caches. For interacting surfaces compare clearance, intended compression and projected visibility through the closest approach. An origin-to-origin distance cannot prove surface contact. If a silhouette overlap is ambiguous, record that uncertainty. Invalidate affected caches after changing an upstream control.

## 6. Synchronized audio in VSE

Use this only for an available soundtrack. Place the timeline-aligned working WAV at frame 1. Preserve existing source timing, leading silence and intentional pauses. Avoid adding any offset or changing speed. Keep the final mux to one selected soundtrack.

```python
import bpy, os
scene = bpy.context.scene
editor = scene.sequence_editor or scene.sequence_editor_create()
strips = editor.strips if hasattr(editor, 'strips') else editor.sequences
wav = r"<ABS_PATH_TO_REF_AUDIO_WAV>"
def canonical(p):
    return os.path.normcase(os.path.realpath(bpy.path.abspath(p)))
matches = [s for s in strips if s.type == 'SOUND' and s.sound
           and canonical(s.sound.filepath) == canonical(wav)]
if matches:
    assert len(matches) == 1 and matches[0].frame_final_start == 1, 'Review audio alignment in a copy'
    ref = matches[0]
else:
    channel = max((s.channel for s in strips), default=0) + 1
    ref = strips.new_sound('RefAudio', wav, channel=channel, frame_start=1)
```

Inspect existing packed audio as well as file paths. If external audio changes, replace only the known project reference in a versioned copy, repack and reopen it to verify. Do not remove other sound strips. Test the decoded MP4 audio, not just timeline markers.

## 7. `look` Budget Discipline

- Quick placement / modeling checks: `look(mode="viewport", shading="material", max_size=512)`
- Multi-angle character QA: `look(mode="angles", target=[...], shading="material", max_size=512)`
- Rig & bone alignment QA: `look(mode="angles", shading="xray", views=["front", "right"], target=[...], max_size=512)`
- Camera match & lighting QA: `look(mode="camera", shading="rendered", max_size=768)`
- Final motion & anti-clipping strip QA: `look(mode="frames", view="camera", frames=[...], shading="rendered", max_size=768)`

## 8. Production checks

- At the target resolution benchmark several consecutive frames, including a demanding shot. Check the actual render process for GPU device selection and denoising; the interactive session and background renderer can have different preferences. Set supported devices in the isolated process only, benchmark after warm-up, and inspect noise and edges before choosing quality. Reuse scene data where memory permits.
- At camera transitions inspect both neighboring frames. Check for foreground objects crossing the camera, Euler wrap-around, unintended separation, intersection, and visibility pops. Verify the repaired range and its boundaries before reusing prior work.
- Record the scene revision, range, engine, samples, dimensions, fps and sound alignment. On resume validate file integrity and revision before skipping existing frames. A file count alone is insufficient. Verify decoded duration and frame count as well as audio alignment and key event timing.
