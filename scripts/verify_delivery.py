"""Compare decoded video timing, frame integrity and selected audio. Requires ffmpeg, ffprobe, numpy and scipy."""

import argparse
import json
import subprocess as sp
import sys
from pathlib import Path

import numpy as np
from scipy.signal import correlate, correlation_lags


def run(cmd):
    return sp.run(cmd, check=True, stdout=sp.PIPE).stdout


def probe(path):
    streams = json.loads(
        run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)])
    )["streams"]
    video = next(v for v in streams if v["codec_type"] == "video")
    audio = [s for s in streams if s["codec_type"] == "audio"]
    frames = json.loads(
        run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_frames",
                "-show_entries",
                "frame=best_effort_timestamp_time,duration_time,pkt_duration_time",
                "-of",
                "json",
                str(path),
            ]
        )
    )["frames"]
    times = np.array([float(r["best_effort_timestamp_time"]) for r in frames])
    if len(times) == 0 or not np.isfinite(times).all() or np.any(np.diff(times) <= 0):
        raise ValueError("invalid presentation timeline")
    last = frames[-1]
    tail = last.get("duration_time") or last.get("pkt_duration_time")
    duration = (
        float(times[-1] - times[0] + float(tail)) if tail else float(video["duration"])
    )
    return {
        "width": video["width"],
        "height": video["height"],
        "frames": len(times),
        "start": float(times[0]),
        "duration": duration,
        "fps": video["avg_frame_rate"],
        "audio_tracks": len(audio),
    }, times - times[0]


def framescan(path):
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-i",
        str(path),
        "-map",
        "0:v:0",
        "-vf",
        "scale=480:270,format=gray",
        "-fps_mode",
        "passthrough",
        "-f",
        "rawvideo",
        "-",
    ]
    prev = None
    count = 0
    flat = []
    still = []
    with sp.Popen(cmd, stdout=sp.PIPE) as p:
        while True:
            data = p.stdout.read(480 * 270)
            if not data:
                break
            if len(data) != 480 * 270:
                raise ValueError("short decoded frame")
            count += 1
            image = np.frombuffer(data, dtype=np.uint8).astype(float)
            if image.std() < 2:
                flat.append(count)
            if (
                prev is not None
                and np.abs(image - prev).mean() < 0.08
                and np.abs(image - prev).max() < 8
            ):
                still.append(count)
            prev = image
        if p.wait():
            raise ValueError("decode error")
    return count, flat, still


RATE = 12000


def sound(path, anchor):
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-xerror"]
    if anchor is not None:
        cmd += ["-copyts"]
    cmd += ["-i", str(path), "-map", "0:a:0"]
    if anchor is not None:
        cmd += ["-af", f"asetpts=PTS-({anchor})/TB,aresample={RATE}:first_pts=0"]
    cmd += ["-ac", "2", "-ar", str(RATE), "-f", "f32le", "-"]
    return np.frombuffer(run(cmd), dtype="<f4").reshape(-1, 2)


def audio_windows(ref, dst, limit_ms):
    results = []
    for i, chunk in enumerate(np.array_split(np.arange(len(ref)), 3)):
        if len(chunk) < 10:
            continue
        start = int(chunk[0])
        end = int(chunk[-1]) + 1
        x = ref[start:end].astype(float)
        channel = int(np.argmax(x.std(axis=0)))
        x = x[:, channel] - x[:, channel].mean()
        pad = min(len(chunk) // 2, RATE // 2)
        a = max(0, start - pad)
        y = dst[a : end + pad, channel].astype(float)
        if not len(y) or x.std() < 1e-7 or y.std() < 1e-7:
            results.append(
                {
                    "section": i + 1,
                    "status": "UNVERIFIED",
                    "reason": "insufficient signal",
                }
            )
            continue
        y -= y.mean()
        c = correlate(y, x, method="fft")
        shifts = correlation_lags(len(y), len(x)) + a - start
        c[np.abs(shifts) > pad] = -np.inf
        peak = int(np.argmax(c))
        lag = int(shifts[peak])
        offset = lag + start - a
        xx = x[max(0, -offset) : min(len(x), len(y) - offset)]
        yy = y[max(0, offset) : min(len(y), len(x) + offset)]
        score = float(xx @ yy / max(1e-15, np.linalg.norm(xx) * np.linalg.norm(yy)))
        ms = lag * 1000 / RATE
        other = c[np.abs(shifts - lag) > max(1, limit_ms * RATE / 1000)]
        ambiguous = bool(other.size and other.max() >= 0.98 * c[peak])
        status = (
            "UNVERIFIED"
            if ambiguous or score < 0.7
            else "FAIL"
            if abs(ms) > limit_ms
            else "PASS"
        )
        results.append(
            {
                "section": i + 1,
                "offset_ms": round(ms, 3),
                "correlation": round(score, 4),
                "ambiguous": ambiguous,
                "status": status,
            }
        )
    return results


def verify(source, render, audio=None, silent=False, limit_ms=None):
    a, t = probe(source)
    b, u = probe(render)
    issues = []
    pending = []
    report = {"reference": a, "render": b, "issues": issues, "review": pending}
    for key in ("width", "height", "frames"):
        if a[key] != b[key]:
            issues.append(key)
    if len(t) == len(u):
        err = float(np.max(np.abs(t - u)))
        report["max_pts_error_ms"] = round(err * 1000, 3)
        if err > 0.0011:
            issues.append("presentation timestamps")
    if abs(a["duration"] - b["duration"]) > 0.0011:
        issues.append("video duration")
    observed, flat, still = framescan(render)
    if observed != b["frames"]:
        issues.append("decoded count")
    if flat or still:
        _, fa, sa = framescan(source)
        for name, rows, baseline in [("flat", flat, fa), ("still", still, sa)]:
            extra = sorted(set(rows) - set(baseline))
            if extra:
                pending.append({name: extra})
    expected = 0 if silent else int(audio is not None or a["audio_tracks"] > 0)
    if b["audio_tracks"] != expected:
        issues.append("audio stream count")
    elif expected:
        ref = sound(audio or source, None if audio else a["start"])
        dst = sound(render, b["start"])
        threshold = (
            limit_ms if limit_ms is not None else 1000 * a["duration"] / a["frames"]
        )
        if not np.isfinite(threshold) or threshold < 0:
            raise ValueError("invalid sync tolerance")
        report["audio_tolerance_ms"] = threshold
        report["audio_length_difference_ms"] = round(
            (len(dst) - len(ref)) * 1000 / RATE, 3
        )
        if abs(report["audio_length_difference_ms"]) > threshold:
            pending.append("audio lengths differ, check padding and tails")
        windows = audio_windows(ref, dst, threshold)
        report["audio_windows"] = windows
        if any(w["status"] == "FAIL" for w in windows):
            issues.append("audio offset")
        if len(windows) != 3 or any(w["status"] == "UNVERIFIED" for w in windows):
            pending.append("audio correlation inconclusive")
    report["status"] = "FAIL" if issues else "UNVERIFIED" if pending else "PASS"
    return report


def compare(source, render, output, start, end):
    if start < 1 or end < start:
        raise ValueError("invalid inclusive range")
    a, t = probe(source)
    b, u = probe(render)
    if end > min(len(t), len(u)) or (a["width"], a["height"]) != (
        b["width"],
        b["height"],
    ):
        raise ValueError("different dimensions or missing frames")
    trim = f"trim=start_frame={start - 1}:end_frame={end},setpts=PTS-STARTPTS,setsar=1"
    graph = f"[0:v:0]{trim}[l];[1:v:0]{trim}[r];[l][r]hstack=shortest=1[out]"
    if np.max(np.abs(t[start - 1 : end] - u[start - 1 : end])) > 0.0011:
        raise ValueError("timebase mismatch, inspect timestamps before comparing")
    # Use frame indices on a common timebase only for a constant frame rate comparison.
    if len(t) > 2 and np.max(np.abs(np.diff(t) - np.mean(np.diff(t)))) > 0.0011:
        raise ValueError("variable rate: use timestamp-matched stills")
    graph = graph.replace("setpts=PTS-STARTPTS", f"settb=AVTB,setpts=N/({a['fps']})/TB")
    run(
        [
            "ffmpeg",
            "-nostdin",
            "-n",
            "-v",
            "error",
            "-i",
            str(source),
            "-i",
            str(render),
            "-filter_complex",
            graph,
            "-map",
            "[out]",
            "-an",
            "-c:v",
            "libx264",
            "-crf",
            "16",
            "-r",
            a["fps"],
            "-pix_fmt",
            "yuv420p",
            str(output),
        ]
    )
    details, _ = probe(output)
    if details["frames"] != end - start + 1:
        raise ValueError("comparison frame count differs")
    return {
        "left": str(source),
        "right": str(render),
        "first": start,
        "last": end,
        "output": str(output),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path)
    ap.add_argument("render", type=Path)
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--audio", type=Path)
    group.add_argument("--silent", action="store_true")
    ap.add_argument("--limit-ms", type=float)
    ap.add_argument("--compare", type=Path)
    ap.add_argument("--frames", type=int, nargs=2)
    args = ap.parse_args()
    if args.compare and not args.frames or args.frames and not args.compare:
        ap.error("use --compare OUTPUT --frames FIRST LAST together")
    try:
        result = (
            compare(args.source, args.render, args.compare, *args.frames)
            if args.compare
            else verify(
                args.source, args.render, args.audio, args.silent, args.limit_ms
            )
        )
    except (ValueError, KeyError, OSError, StopIteration, sp.CalledProcessError) as err:
        result = {"status": "UNVERIFIED", "reason": str(err)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit({"FAIL": 1, "UNVERIFIED": 2}.get(result.get("status"), 0))
