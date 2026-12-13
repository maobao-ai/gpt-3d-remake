#!/usr/bin/env python3
"""
Stage 0 Automatic Audio Detection, Analysis & Intelligent Frame Sampler
for blender-3d-remake.

Uses local ffprobe/ffmpeg. An explicit companion track starts at video time zero.
Otherwise preserve the embedded track timing relative to the first video frame.
Audio transients and scene cuts guide sampling, without inferring their meaning.
"""

import argparse
from fractions import Fraction
import datetime
import json
import math
import re
import shutil
import struct
import subprocess
import sys
import wave
from pathlib import Path


def run_cmd(cmd: list[str]) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stderr}")
    return proc


def source_rate(stream: dict) -> Fraction:
    for key in ('avg_frame_rate','r_frame_rate'):
        try:
            rate = Fraction(str(stream.get(key)))
        except (ValueError, ZeroDivisionError):
            continue
        if rate > 0:
            return rate
    raise ValueError('Missing source frame rate. Verify video timestamps before sampling.')


def probe_video(video_path: Path) -> dict:
    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_format",
        "-show_streams",
        "-of", "json",
        str(video_path),
    ]
    res = run_cmd(cmd)
    data = json.loads(res.stdout)

    v_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    if not v_stream:
        raise RuntimeError(f"No video stream found in {video_path}")

    width, height = (int(v_stream.get(key) or 0) for key in ('width','height'))
    if min(width,height) <= 0:
        raise ValueError('Missing video dimensions')
    rate = source_rate(v_stream)
    fps = float(rate)
    start = v_stream.get('start_time')
    video_start = float(start) if start not in (None, '', 'N/A') else None

    duration = None
    for candidate in (v_stream.get("duration"), data.get("format", {}).get("duration")):
        if candidate not in (None, "N/A", ""):
            try:
                duration = float(candidate)
                break
            except ValueError:
                pass

    nb_frames = v_stream.get("nb_frames")
    total_frames = int(nb_frames) if nb_frames not in (None, "N/A", "") else None

    if duration is None or total_frames is None:
        count_cmd = [
            "ffprobe", "-v", "error", "-count_frames",
            "-select_streams", "v:0",
            "-show_entries", "stream=nb_read_frames",
            "-of", "default=nokey=1:noprint_wrappers=1",
            str(video_path),
        ]
        try:
            cnt = int(run_cmd(count_cmd).stdout.strip())
            if total_frames is None:
                total_frames = cnt
            if duration is None:
                duration = cnt / fps
        except Exception:
            if duration is None:
                duration = 0.0
            if total_frames is None:
                total_frames = max(1, int(round(duration * fps)))

    return {
        "video_path": str(video_path.resolve()),
        "width": width,
        "height": height,
        "fps": fps,
        "fps_fraction": str(rate),
        "video_start_sec": video_start,
        "duration_sec": round(duration, 4),
        "total_frames": total_frames,
        "has_audio_stream": a_stream is not None,
        "audio_codec": a_stream.get("codec_name") if a_stream else None,
        "audio_sample_rate": int(a_stream.get("sample_rate")) if a_stream and a_stream.get("sample_rate") else None,
        "audio_channels": int(a_stream.get("channels")) if a_stream and a_stream.get("channels") else None,
    }


def extract_audio(source_path: Path, wav_path: Path, video_start: float | None = None) -> None:
    cmd = ['ffmpeg', '-y', '-v', 'error']
    if video_start is not None:
        cmd.append('-copyts')
    cmd += ['-i', str(source_path), '-map', '0:a:0', '-vn']
    if video_start is not None:
        # Represent the container's existing A/V timing in a WAV starting at frame 1.
        cmd += ['-af', f'asetpts=PTS-({video_start})/TB,aresample=44100:first_pts=0']
    cmd += ['-acodec', 'pcm_s16le', '-ar', '44100', '-ac', '2', str(wav_path)]
    run_cmd(cmd)


def analyze_wav_peaks(
    wav_path: Path,
    fps: float,
    total_frames: int,
    window_ms: float = 25.0,
    min_gap_ms: float = 180.0,
    max_peaks: int = 24,
) -> dict:
    with wave.open(str(wav_path), "rb") as wf:
        n_channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        framerate = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)

    if sampwidth != 2:
        raise RuntimeError(f"Expected 16-bit PCM wav, got sampwidth={sampwidth}")

    total_samples = len(raw) // 2
    samples = struct.unpack(f"<{total_samples}h", raw)

    if n_channels == 2:
        mono = [math.hypot(samples[i], samples[i+1]) / (32768.0 * math.sqrt(2)) for i in range(0, total_samples, 2)]
    else:
        mono = [s / 32768.0 for s in samples]

    win_len = max(1, int(framerate * window_ms / 1000.0))
    hop_len = max(1, win_len // 2)

    rms_vals = []
    times = []
    for start in range(0, len(mono), hop_len):
        chunk = mono[start : start + win_len]
        rms = math.sqrt(sum(x * x for x in chunk) / len(chunk))
        rms_vals.append(rms)
        times.append((start + len(chunk) * 0.5) / framerate)

    if not rms_vals:
        return {"audio_duration_sec": 0.0, "global_peak_db": -120.0, "is_audible": False, "peaks": [], "silence_spans": []}

    max_rms = max(rms_vals)
    mean_rms = sum(rms_vals) / len(rms_vals)
    std_rms = math.sqrt(sum((v - mean_rms) ** 2 for v in rms_vals) / len(rms_vals))

    def to_db(v: float) -> float:
        return round(20.0 * math.log10(max(v, 1e-6)), 2)

    global_peak_db = to_db(max_rms)
    # Quiet passages are content. Only a genuinely empty PCM track is silent.
    is_audible = max_rms > 0.0
    if not is_audible:
        return {
            "audio_duration_sec": round(len(mono) / framerate, 4),
            "global_peak_db": global_peak_db,
            "is_audible": False,
            "peaks": [],
            "silence_spans": [],
        }

    flux = [0.0] + [max(0.0, rms_vals[i] - rms_vals[i - 1]) for i in range(1, len(rms_vals))]
    mean_flux = sum(flux) / len(flux)
    std_flux = math.sqrt(sum((v - mean_flux) ** 2 for v in flux) / len(flux))

    rms_thresh = max(mean_rms + 0.85 * std_rms, max_rms * 0.18, 0.015)
    flux_thresh = max(mean_flux + 1.1 * std_flux, max(flux) * 0.18, 0.01)

    candidates = []
    for i in range(1, len(rms_vals) - 1):
        is_rms_local_max = rms_vals[i] >= rms_vals[i - 1] and rms_vals[i] >= rms_vals[i + 1] and rms_vals[i] >= rms_thresh
        is_flux_spike = flux[i] >= flux[i - 1] and flux[i] >= flux[i + 1] and flux[i] >= flux_thresh and rms_vals[i] >= max_rms * 0.12
        if is_rms_local_max or is_flux_spike:
            score = (rms_vals[i] / max(max_rms, 1e-6)) * 0.65 + (flux[i] / max(max(flux), 1e-6)) * 0.35
            candidates.append((score, i))

    candidates.sort(key=lambda x: x[0], reverse=True)
    min_gap_sec = min_gap_ms / 1000.0
    selected_indices = []
    for score, idx in candidates:
        t = times[idx]
        if all(abs(t - times[s_idx]) >= min_gap_sec for s_idx in selected_indices):
            selected_indices.append(idx)
        if len(selected_indices) >= max_peaks:
            break

    selected_indices.sort()
    peaks = []
    for rank, idx in enumerate(selected_indices, start=1):
        t = times[idx]
        frame_num = max(1, min(total_frames, int(round(t * fps)) + 1))
        rel_strength = rms_vals[idx] / max(max_rms, 1e-6)
        kind = "high" if rel_strength >= 0.6 else ("medium" if rel_strength >= 0.3 else "low")
        peaks.append({
            "index": rank,
            "time_sec": round(t, 3),
            "blender_frame": frame_num,
            "rms": round(rms_vals[idx], 4),
            "db": to_db(rms_vals[idx]),
            "relative_strength": round(rel_strength, 3),
            "intensity_tag": kind,
        })

    silence_thresh = max(max_rms * 0.04, 0.004)
    silence_spans = []
    in_sil = False
    sil_start = 0.0
    for t, v in zip(times, rms_vals):
        if v <= silence_thresh and not in_sil:
            in_sil = True
            sil_start = t
        elif v > silence_thresh and in_sil:
            in_sil = False
            if t - sil_start >= 0.35:
                silence_spans.append({
                    "start_sec": round(sil_start, 3),
                    "end_sec": round(t, 3),
                    "start_frame": max(1, int(round(sil_start * fps)) + 1),
                    "end_frame": max(1, min(total_frames, int(round(t * fps)) + 1)),
                    "duration_sec": round(t - sil_start, 3),
                })
    if in_sil and times[-1] - sil_start >= 0.35:
        silence_spans.append({
            "start_sec": round(sil_start, 3),
            "end_sec": round(times[-1], 3),
            "start_frame": max(1, int(round(sil_start * fps)) + 1),
            "end_frame": total_frames,
            "duration_sec": round(times[-1] - sil_start, 3),
        })

    return {
        "audio_duration_sec": round(len(mono) / framerate, 4),
        "global_peak_db": global_peak_db,
        "is_audible": True,
        "peaks": peaks,
        "silence_spans": silence_spans,
    }


def detect_visual_scene_changes(video_path: Path, fps: float, total_frames: int, threshold: float = 0.12) -> list[dict]:
    """Detect camera cuts and sharp visual transitions via ffmpeg scene filter."""
    cmd = [
        "ffmpeg", "-v", "info",
        "-i", str(video_path),
        "-vf", f"select='gt(scene,{threshold})',showinfo",
        "-f", "null", "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    events = []
    seen_frames = set()
    for line in proc.stderr.splitlines():
        if "pts_time:" in line:
            m = re.search(r"pts_time:([0-9.]+)", line)
            if m:
                t = float(m.group(1))
                f_num = max(1, min(total_frames, int(round(t * fps)) + 1))
                if f_num not in seen_frames:
                    seen_frames.add(f_num)
                    events.append({
                        "index": len(events) + 1,
                        "time_sec": round(t, 3),
                        "blender_frame": f_num,
                    })
    return events


def extract_specific_frames(video_path: Path, frames_dir: Path, frame_numbers: list[int], prefix: str) -> list[str]:
    if not frame_numbers:
        return []
    sorted_frames = sorted(set(frame_numbers))
    select_expr = "+".join(f"eq(n\\,{f - 1})" for f in sorted_frames)
    temp_dir = frames_dir / f"_{prefix}_tmp"
    temp_dir.mkdir(exist_ok=True)
    extracted = []
    try:
        run_cmd([
            "ffmpeg", "-y", "-v", "error",
            "-i", str(video_path),
            "-vf", f"select='{select_expr}'",
            "-vsync", "0",
            "-q:v", "2",
            str(temp_dir / "f_%04d.jpg"),
        ])
        tmp_imgs = sorted(temp_dir.glob("f_*.jpg"))
        for img_path, f_num in zip(tmp_imgs, sorted_frames):
            dest = frames_dir / f"{prefix}_f{f_num:04d}.jpg"
            shutil.move(str(img_path), str(dest))
            extracted.append(dest.name)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
    return extracted


def extract_frames(
    video_path: Path,
    frames_dir: Path,
    meta: dict,
    audio_mode: str,
    peaks: list[dict],
    visual_cuts: list[dict],
    base_fps: float,
) -> tuple[list[str], list[str], float]:
    frames_dir.mkdir(parents=True, exist_ok=True)

    # In no_audio mode, bump baseline fps to at least 4.0 so silent videos keep sharp timing precision
    effective_base_fps = base_fps if audio_mode == "with_audio" else max(base_fps, 4.0)

    run_cmd([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(video_path),
        "-vf", f"fps={effective_base_fps}",
        "-q:v", "2",
        str(frames_dir / "base_%04d.jpg"),
    ])

    total = meta["total_frames"]

    # Dense frames around audio peaks (when with_audio)
    peak_frame_nums = []
    for p in peaks[:12]:
        bf = p["blender_frame"]
        for delta in (-1, 0, 1):
            peak_frame_nums.append(max(1, min(total, bf + delta)))
    peak_files = extract_specific_frames(video_path, frames_dir, peak_frame_nums, "peak")

    # Dense frames around visual scene cuts (always useful, critical in no_audio mode)
    cut_frame_nums = []
    for c in visual_cuts[:10]:
        bf = c["blender_frame"]
        for delta in (-1, 0, 1):
            cut_frame_nums.append(max(1, min(total, bf + delta)))
    visual_files = extract_specific_frames(video_path, frames_dir, cut_frame_nums, "cut")

    return peak_files, visual_files, effective_base_fps


def build_contact_sheet(frames_dir: Path, sheet_path: Path, cols: int = 4) -> bool:
    base_imgs = sorted(frames_dir.glob("base_*.jpg"))
    if not base_imgs:
        return False
    count = len(base_imgs)
    if count > 16:
        step = count / 16.0
        selected = [base_imgs[int(i * step)] for i in range(16)]
    else:
        selected = base_imgs

    rows = math.ceil(len(selected) / cols)
    temp_list = frames_dir / "_sheet_tmp"
    temp_list.mkdir(exist_ok=True)
    for idx, src in enumerate(selected, start=1):
        shutil.copy2(src, temp_list / f"t_{idx:03d}.jpg")

    try:
        run_cmd([
            "ffmpeg", "-y", "-v", "error",
            "-i", str(temp_list / "t_%03d.jpg"),
            "-vf", f"scale=360:-1,tile={cols}x{rows}:padding=6:margin=6:color=black",
            "-frames:v", "1",
            "-q:v", "3",
            str(sheet_path),
        ])
        return True
    finally:
        shutil.rmtree(temp_list, ignore_errors=True)


def write_markdown_report(
    md_path: Path,
    meta: dict,
    audio_mode: str,
    audio_reason: str,
    audio_info: dict,
    visual_cuts: list[dict],
    peak_files: list[str],
    visual_files: list[str],
    effective_base_fps: float,
) -> None:
    lines = [
        "# Stage 0: Reference Video & Audio Analysis Report",
        "",
        "## Audio Detection Result",
        f"- **Audio Mode**: `{audio_mode}` ({audio_reason})",
        f"- **Timing Master Clock**: `{'Source timeline with audio and visual cues' if audio_mode == 'with_audio' else 'Visual Rhythm Only (Silent Mode)'}`",
        f"- **Selected soundtrack**: {meta['audio_source']} (no retiming)",
        f"- **Audio minus video duration (s)**: {meta.get('audio_duration_difference_sec', 'n/a')}",
        f"- **Baseline Frame Sampling Rate**: `{effective_base_fps} fps`",
        "",
        "## Video & Audio Metadata",
        f"- **Source Video**: `{meta['video_path']}`",
        f"- **Resolution**: `{meta['width']}x{meta['height']}`",
        f"- **FPS**: `{meta['fps']}`",
        f"- **Duration**: `{meta['duration_sec']}s` ({meta['total_frames']} frames)",
        f"- **Container Audio Stream**: `{'Yes' if meta['has_audio_stream'] else 'No'}`",
        "",
    ]

    if meta.get('external_audio_path'):
        lines.extend([f"- **External Audio**: `{meta['external_audio_path']}` "
                      f"({meta['audio_codec']}, {meta['audio_sample_rate']} Hz, {meta['audio_channels']} ch)", ""])
    if audio_mode == "with_audio":
        lines.append(f"## Audio Peak & SFX Timing Table (Global Peak: `{audio_info['global_peak_db']} dB`)")
        lines.append("")
        if audio_info["peaks"]:
            lines.append("| # | Time (s) | Blender Frame | Level (dB) | Relative Strength | Intensity Tag |")
            lines.append("|---|----------|---------------|------------|-------------------|---------------|")
            for p in audio_info["peaks"]:
                lines.append(
                    f"| {p['index']} | `{p['time_sec']:.3f}s` | **Frame {p['blender_frame']}** | "
                    f"{p['db']} dB | {p['relative_strength']} | `{p['intensity_tag']}` |"
                )
        else:
            lines.append("_Audible track present, but no sharp transient peaks exceeded threshold._")
        lines.append("")

        lines.append("## Low-level audio intervals")
        if audio_info["silence_spans"]:
            for s in audio_info["silence_spans"]:
                lines.append(
                    f"- `{s['start_sec']}s` - `{s['end_sec']}s` "
                    f"(Frames **{s['start_frame']}-{s['end_frame']}**, duration `{s['duration_sec']}s`)"
                )
        else:
            lines.append("- None (>= 0.35s) detected.")
        lines.append("")
    else:
        lines.append("## Silent Video Handling (No Audible Audio Track)")
        lines.append("- Used visual timing for sampling and ran visual scene-cut detection.")
        lines.append("- If a separate audio file exists, re-run with `--audio <ABS_AUDIO_PATH>`.")
        lines.append("")

    lines.append("## Detected Visual Scene Cuts / Sharp Transitions")
    if visual_cuts:
        for c in visual_cuts:
            lines.append(f"- Cut #{c['index']}: `{c['time_sec']:.3f}s` (**Frame {c['blender_frame']}**)")
    else:
        lines.append("- No hard scene cuts detected above threshold (single continuous shot or subtle motion).")
    lines.append("")

    lines.append("## Extracted Dense Frames")
    lines.append(f"- **Audio Peak Frames**: {', '.join(f'`{f}`' for f in peak_files) if peak_files else '_None_'}")
    lines.append(f"- **Visual Cut Frames**: {', '.join(f'`{f}`' for f in visual_files) if visual_files else '_None_'}")
    lines.append("")

    md_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Detect audio presence, analyze peaks or visual rhythm, and sample frames.")
    parser.add_argument("--video", required=True, help="Absolute path to reference video")
    parser.add_argument("--audio", default=None, help="Already synced companion audio, takes precedence over embedded audio")
    parser.add_argument(
        "--out-dir",
        default=None,
        help="Optional output directory. Defaults to a new YYYYMMDD_HHMMSS folder under current working directory.",
    )
    parser.add_argument("--base-fps", type=float, default=2.0, help="Baseline frame sampling rate (auto-bumped >=4.0 if silent)")
    parser.add_argument("--min-gap-ms", type=float, default=180.0, help="Minimum ms between detected audio peaks")
    args = parser.parse_args()

    video_path = Path(args.video)
    if args.out_dir:
        out_dir = Path(args.out_dir)
    else:
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        out_dir = Path.cwd() / ts
    if not video_path.exists():
        print(f"ERROR: Video not found: {video_path}", file=sys.stderr)
        return 1

    out_dir.mkdir(parents=True, exist_ok=True)
    out_dir = out_dir.resolve()
    frames_dir = out_dir / "ref_frames"
    wav_path = out_dir / "ref_audio.wav"
    peaks_json = out_dir / "audio_peaks.json"
    analysis_md = out_dir / "audio_analysis.md"
    sheet_path = out_dir / "contact_sheet.jpg"

    meta = probe_video(video_path)
    audio_info = {"audio_duration_sec": 0.0, "global_peak_db": -120.0, "is_audible": False, "peaks": [], "silence_spans": []}

    audio_source = None
    audio_mode = "no_audio"
    audio_reason = "no_audio_stream"

    if args.audio:
        ext_audio = Path(args.audio)
        if not ext_audio.exists():
            print(f"ERROR: External audio not found: {ext_audio}", file=sys.stderr)
            return 1
        audio_source = ext_audio
        probe = run_cmd(['ffprobe', '-v', 'error', '-select_streams', 'a:0',
                         '-show_entries', 'stream=codec_name,sample_rate,channels',
                         '-of', 'json', str(ext_audio)])
        streams = json.loads(probe.stdout).get('streams', [])
        if not streams:
            print('ERROR: External file has no audio stream.', file=sys.stderr)
            return 1
        stream = streams[0]
        meta.update(external_audio_path=str(ext_audio.resolve()),
                    audio_codec=stream['codec_name'], audio_sample_rate=int(stream['sample_rate']),
                    audio_channels=int(stream['channels']))

    elif meta['has_audio_stream']:
        audio_source = video_path
    meta['audio_source'] = 'external' if args.audio else ('embedded' if audio_source else 'none')
    if audio_source is not None:
        reuse_wav = wav_path.exists() and audio_source.samefile(wav_path)
        if reuse_wav:
            with wave.open(str(wav_path), 'rb') as existing:
                if existing.getsampwidth() != 2 or existing.getnchannels() not in (1, 2):
                    raise ValueError('Use a different output directory to convert this input WAV.')
        else:
            extract_audio(audio_source, wav_path, None if args.audio else meta['video_start_sec'])
        audio_info = analyze_wav_peaks(
            wav_path,
            fps=meta["fps"],
            total_frames=meta["total_frames"],
            min_gap_ms=args.min_gap_ms,
        )
        if audio_info["is_audible"]:
            audio_mode = "with_audio"
            audio_reason = "audible_track_detected"
        else:
            audio_mode = "no_audio"
            audio_reason = "silent_audio_track"
            # Keep the supplied timing, including silent tracks, for review.

        meta['audio_duration_difference_sec'] = round(audio_info['audio_duration_sec'] - meta['duration_sec'], 6)
    visual_cuts = detect_visual_scene_changes(video_path, fps=meta["fps"], total_frames=meta["total_frames"])
    peak_files, visual_files, effective_base_fps = extract_frames(
        video_path, frames_dir, meta, audio_mode, audio_info["peaks"], visual_cuts, base_fps=args.base_fps
    )
    sheet_ok = build_contact_sheet(frames_dir, sheet_path)

    payload = {
        "audio_mode": audio_mode,
        "audio_reason": audio_reason,
        "effective_base_fps": effective_base_fps,
        "metadata": meta,
        "audio_analysis": audio_info,
        "visual_cuts": visual_cuts,
        "outputs": {
            "audio_wav": str(wav_path) if audio_mode == "with_audio" else None,
            "frames_dir": str(frames_dir),
            "peak_dense_frames": peak_files,
            "visual_cut_frames": visual_files,
            "contact_sheet": str(sheet_path) if sheet_ok else None,
        },
    }
    peaks_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    write_markdown_report(
        analysis_md, meta, audio_mode, audio_reason, audio_info, visual_cuts, peak_files, visual_files, effective_base_fps
    )

    print(json.dumps({
        "status": "ok",
        "work_dir": str(out_dir),
        "audio_source": meta["audio_source"],
        "audio_mode": audio_mode,
        "audio_reason": audio_reason,
        "resolution": f"{meta['width']}x{meta['height']}",
        "fps": meta["fps"],
        "total_frames": meta["total_frames"],
        "effective_base_fps": effective_base_fps,
        "peaks_detected": len(audio_info["peaks"]),
        "visual_cuts_detected": len(visual_cuts),
        "analysis_md": str(analysis_md),
        "peaks_json": str(peaks_json),
        "contact_sheet": str(sheet_path) if sheet_ok else None,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
