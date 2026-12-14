# gpt-3d-remake

[简体中文](README.md) | **English**

> 𝕏 **Follow [@maobao_ai](https://x.com/maobao_ai) on X** for more controllable AI visual skills.

> **Reference 3D Video → Audio/Beat Analysis → Character IP Swap & 3D Material Matching → Blender MCP 1:1 Rebuild → Quantitative Geometry & Delivery QA**  
> Agent Skill for 1:1 3D video remake & character swap via Blender MCP — supports **Antigravity (Nano Banana)** & **Codex / ChatGPT**.
>
> **Recommended Model**: **`gpt-6.3-astra` or above / `gemini-neon` or above** is recommended for the best spatial reasoning, Blender modeling/rigging precision, anti-clipping control, and multi-stage QA consistency.

![gpt-3d-remake Showcase](assets/showcase_poster.png)

---

## Features

* **Strict Input Gate (Stylized Non-Photorealistic 3D Only)**: Automatically checks extracted frames before any production work — supports **stylized, non-photorealistic 3D animations** (cartoon, vinyl toy, low-poly, clay, geometric, etc.) and **immediately rejects non-3D videos** (live-action, 2D animation, flat motion graphics, screen recordings) **or realistic/photorealistic videos** (photorealistic CGI, realistic AI video) to prevent wasted runs.
* **End-to-End 1:1 3D Video Remake (With or Without Characters)**: Automatically probes resolution, FPS, scene cuts, and audio peaks from the reference video, then drives Blender via Blender MCP to recreate cameras, lighting, environments, props, rigging, and keyframed motion. No-character shots and background-only scenes automatically skip character casting.
* **Dual-Platform Image Generation & 3D Style Matching (Antigravity + Codex / ChatGPT)**:
  * **Antigravity Built-in Image Mode**: Directly invokes Antigravity's built-in `image-generator` (Nano Banana) for both text-to-image (`generate`) and reference-guided 3D material/style conversion or missing-view completion (`edit`), capped at 3 concurrent calls per batch.
  * **Codex / ChatGPT Explicit Model Allowlist**: Supports verified explicit model IDs (`gpt-image-2.6-flare`, `gpt-image-2.6-sunburst`).
  * **Mandatory Prompt Archiving & Clean Fallback**: Archives every full bilingual prompt to `prompts/` with versioning before calling any image tool. If no eligible image capability is available, pauses cleanly and delivers all prompts for manual image generation and seamless resume.
* **Gated Approvals & Resumable State**: Persists full project state in `video_remake_mapping.yaml` with explicit checkpoints for casting, missing assets, and **final character lineup approval**, supporting partial revisions and mid-pipeline resume.
* **Built-in 70 Procedural Stylized 3D Presets (Eliminating "Cheap Plastic Look", Token Waste & API Crashes)**:
  * **50 Stylized PBR Materials** across 5 categories (Vinyl & Blindbox, Clay & Stop-Motion Craft, Character & Wardrobe, Scene & Props, Brick & Stylized FX) built purely from locale-safe Blender shader nodes with zero external textures — replacing trial-and-error shader tuning and saving tokens;
  * **6 Studio & Scene Lighting Rigs + 4 Short-Form / Showcase Camera Templates** (9:16 vertical shorts, 85mm shallow-DoF close-up, 35mm physical comedy wide, 16:9 showcase) for clean cinematic shading from frame 1;
  * **10 Stylized Physics & Comedy Motion Curves** (squash & stretch, impact inertia rebound, anticipation pop, jelly wobble, breathing loop, chibi walk bounce, startled hop, comedic hold, sympathetic head tilt, impact camera shake), natively bridging both Blender 4.x `fcurves` and Blender 5.x layered Actions to prevent script crashes.
* **Automated Quantitative QA**:
  * `scripts/extract_av_and_beats.py`: Detects embedded/external/silent audio, extracts lossless WAV, beat peaks, scene-cut frames, and contact sheets.
  * `scripts/split_swap_sheet.py`: Auto-crops side-by-side (`Left = Original | Right = New`) character swap sheets.
  * `scripts/archive_prompt.py`: Versioned UTF-8 prompt archival with write verification.
  * `scripts/inspect_geometry.py`: Headless Blender sub-frame BVHTree surface intersection, gap upper-bound, and camera projection sampler for anti-clipping verification.
  * `scripts/check_events.py`: Freezes reference baselines (`baseline.lock`) and validates action ownership, interaction timing, and dynamic expression/attachment details.
  * `scripts/verify_delivery.py`: Decodes final renders to verify frame count, resolution, unintended holds/black frames, and audio-video sync drift.
* **Localized Blender 4.x / 5.x Safety Guardrails**: Includes locale-safe shader node lookup (by `node.type` instead of hardcoded English names), VSE audio sync patterns, and safe render-engine fallbacks.

---

## Built-in Stylized 3D Preset Library

![50 Stylized PBR Materials & Production Presets Showcase](assets/presets_showcase.png)

All 70 procedural presets can be browsed from the CLI or applied directly inside Blender MCP / `bpy` (see [references/presets_index.md](references/presets_index.md)):

```powershell
# Browse all built-in presets
python scripts/presets_cli.py
python scripts/presets_cli.py --kind materials
```

```python
import sys
sys.path.insert(0, r"<SKILL_DIR>")
from presets import apply_material, apply_lighting, apply_camera, apply_motion

apply_material("Hero_Body", "vinyl_matte_toy", color="#F28B66")
apply_lighting("fridge_cool_warm_contrast", target=(0, 0, 0.9))
apply_camera("shorts_vertical_hero", target=(0, 0, 0.95))
apply_motion("Fridge_Door", "inertia_rebound", start_frame=25, duration_frames=18, axis="Z")
```

---

## Requirements

1. **Recommended Agent Model**: **`gpt-6.3-astra` or above / `gemini-neon` or above** is recommended.
2. **Agent Environment** (either one):
   * [Google Antigravity](https://antigravity.google/) (built-in `image-generator` / Nano Banana for image generation & editing)
   * OpenAI Codex / ChatGPT (paired with an eligible `gpt-image-2.6` image tool, or manual prompt-and-resume fallback)
3. **Blender 4.x / 5.x + Blender MCP**:
   * Local Blender installation with an active Blender MCP server (`get_addon_status`, `get_scene_info`, `execute_blender_code`, `look`, etc.).
   * `blender` CLI accessible if running headless sub-frame geometry checks (`inspect_geometry.py`).
4. **FFmpeg & ffprobe**: Installed and available in your system `PATH`.
5. **Python 3.10+** & delivery verification dependencies:
   ```bash
   pip install -r requirements.txt
   ```
   *(Pre-processing, sheet cropping, prompt archiving, and event checks use Python stdlib only; `verify_delivery.py` requires `numpy` and `scipy`.)*

---

## Installation

### Option 1: Global Install (Recommended — Shared by Antigravity & Codex)

**Windows (PowerShell):**
```powershell
git clone https://github.com/maobao-ai/gpt-3d-remake.git "$env:USERPROFILE\.agents\skills\gpt-3d-remake"
pip install -r "$env:USERPROFILE\.agents\skills\gpt-3d-remake\requirements.txt"
```

**macOS / Linux:**
```bash
git clone https://github.com/maobao-ai/gpt-3d-remake.git ~/.agents/skills/gpt-3d-remake
pip install -r ~/.agents/skills/gpt-3d-remake/requirements.txt
```

### Option 2: Workspace-Local Install

```bash
git clone https://github.com/maobao-ai/gpt-3d-remake.git .agents/skills/gpt-3d-remake
pip install -r .agents/skills/gpt-3d-remake/requirements.txt
```

---

## Usage

With Blender open and connected to Blender MCP, send your reference 3D video (optionally with replacement character art or side-by-side swap sheets) in **Antigravity** or **Codex**:

```text
Use gpt-3d-remake to recreate this 3D video 1:1 in Blender
```

Or with a character swap:

```text
Use gpt-3d-remake to remake this 3D video with my attached character as the lead, keeping the original staging, cameras, and audio timing
```

The agent runs through structured stages:
1. **Reference Analysis**: Creates an isolated `YYYYMMDD_HHMMSS/` workspace, extracts lossless audio, peak/cut frames, and a contact sheet.
2. **Casting & Final Character Approval**: Identifies foreground characters (recreating background extras directly), handles reuse / 3D style `edit` / generation with archived prompts, and presents the full lineup for approval.
3. **Scene & Camera Rebuild**: Builds cameras, lighting, environment, and props via Blender MCP (`01_scene_base.blend`) and compares rendered frames against the reference.
4. **Modeling, Rigging & Animation**: Builds/rigs characters (`02_chars_rigged.blend`), keyframes audio-synced motion (`03_final_animated.blend`), and runs sub-frame geometry checks on high-risk contacts.
5. **Render & Delivery QA**: Renders the final video and verifies frame integrity, event timing, and A/V sync via `check_events.py` and `verify_delivery.py`.

---

## Repository Structure

```text
gpt-3d-remake/
├── SKILL.md                          # Primary skill entrypoint (progressive disclosure)
├── agents/openai.yaml                # Agent metadata manifest
├── presets/
│   ├── catalog.json                  # 70 stylized presets catalog (50 materials, 6 lighting, 4 cameras, 10 motions)
│   └── blender_presets.py            # Locale-safe Blender 4.x / 5.x procedural preset appliers
├── references/
│   ├── video-analysis.md             # Reference breakdown & timing baseline spec
│   ├── production.md                 # Casting, image modes, modeling & rigging spec
│   ├── quality-review.md             # Local risk checks, action ownership & QA spec
│   ├── blender_mcp_safety.md         # Locale-safe Blender MCP / bpy cheat sheet
│   ├── presets_index.md              # Built-in stylized preset catalog & usage guide
│   └── mapping_schema.yaml           # Project state & resume schema
├── scripts/
│   ├── presets_cli.py                # Zero-dependency preset catalog browser CLI
│   ├── extract_av_and_beats.py       # A/V probe, beat/cut frame sampling & contact sheet
│   ├── split_swap_sheet.py           # Side-by-side comparison sheet cropper
│   ├── archive_prompt.py             # Versioned UTF-8 prompt archiver
│   ├── inspect_geometry.py           # Headless Blender sub-frame BVHTree & gap sampler
│   ├── check_events.py               # Baseline freeze & event/action/detail validator
│   └── verify_delivery.py            # Decoded video integrity & A/V sync checker
└── evals/                            # Automated unit tests & regression scenarios
```

---

## Copyright & Takedown Notice

- **Non-Commercial Technical Demo**: This repository and its documentation showcase are provided solely for non-commercial open-source technical demonstration and educational research. No third-party source videos or audio tracks are hosted or redistributed in this repository.
- **Reference Attribution**: The workflow showcase poster includes a single static reference thumbnail solely to illustrate the input stage; all rights to the original reference work belong to **[@nobodysausage](https://www.youtube.com/@nobodysausage)**. All replacement characters, Blender 3D meshes, rigs, and rendered outputs shown are independently rebuilt original demo assets.
- **User Responsibility**: Users of this skill are solely responsible for ensuring they hold the necessary rights or legal permissions for any reference videos, images, or audio tracks they process. Do not use this tool for unauthorized commercial copying or intellectual property infringement.
- **Contact & 24-Hour Removal Commitment**: If you are a rights holder and believe any demonstration material in this repository infringes your rights or should be removed, please open a [GitHub Issue](https://github.com/maobao-ai/gpt-3d-remake/issues) or reach out via X at [@maobao_ai](https://x.com/maobao_ai). Upon receiving a valid request, we commit to removing the relevant material within **24 hours**.

---

## Author

* X (Twitter): [@maobao_ai](https://x.com/maobao_ai)
* License: [Apache-2.0](LICENSE)
