"""Check independently observed native-frame tracks. See references/quality-review.md.
Exit 0 = recorded checks passed, 1 = mismatch, 2 = unverified or invalid evidence.
The script does not identify events in video. A standalone trace is diagnostic only.
"""

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path


def text(value):
    return isinstance(value, str) and bool(value.strip())


def finite(x):
    return type(x) in (float, int) and math.isfinite(x)


def check(event):
    start, end = event["start"], event["end"]
    if type(start) is not int or type(end) is not int or not 1 <= start <= end:
        raise ValueError("invalid frame range")
    src, dst = event["source"], event["render"]
    for data in (src, dst):
        if not isinstance(data, list) or len(data) != end - start + 1 or None in data:
            raise ValueError("missing observations")
    if event["kind"] in ("visibility", "gesture", "relation"):
        if not all(
            isinstance(s, str)
            and s.strip()
            and s.strip().lower() not in ("unknown", "unverified", "occluded")
            for s in src + dst
        ):
            raise ValueError("invalid state label")
        diff = [i for i, (a, b) in enumerate(zip(src, dst), start) if a != b]
        return {
            "status": "FAIL" if diff else "PASS",
            "mismatches": len(diff),
            "first": next(iter(diff), None),
        }
    if event["kind"] not in ("response", "trajectory"):
        raise ValueError("unsupported event kind")
    noise, tol, timing = event["noise"], event["tolerance"], event.get("timing", 1)
    if (
        not all(map(finite, src + dst + [noise, tol]))
        or min(noise, tol) < 0
        or type(timing) is not int
        or timing < 0
    ):
        raise ValueError("invalid trace or tolerance")

    speed_tol = event.get("speed_tolerance")
    if speed_tol is not None and (not finite(speed_tol) or speed_tol < 0):
        raise ValueError("invalid per-frame speed tolerance")
    if event["kind"] == "trajectory":
        if len(src) < 2:
            raise ValueError("trajectory needs at least two observations")
        return compare_path(src, dst, start, noise, tol, timing, speed_tol, False)

    def trace(data):
        active = [i for i, v in enumerate(data) if abs(v) > noise]
        if not active:
            return None
        peak = max(active, key=lambda i: abs(data[i]))
        return {
            "onset": start + active[0],
            "peak": start + peak,
            "last": start + active[-1],
            "amplitude": data[peak],
        }

    a, b = trace(src), trace(dst)
    issues = []
    if a and (a["onset"] == start or a["last"] == end):
        raise ValueError("extend the reference window to include rest")
    if bool(a) != bool(b):
        issues.append("missing" if a else "invented")
    elif a:
        if a["amplitude"] * b["amplitude"] < 0:
            issues.append("direction")
        if abs(a["amplitude"] - b["amplitude"]) > tol:
            issues.append("amplitude")
        issues.extend(k for k in ("onset", "peak", "last") if abs(a[k] - b[k]) > timing)
        if b["last"] == end or b["onset"] == start:
            issues.append("rest")
    path = (
        compare_path(src, dst, start, noise, tol, timing, speed_tol, True)
        if a and b
        else {}
    )
    if path.get("status") == "FAIL":
        issues.append("path")
    return {
        "status": "FAIL" if issues else "PASS",
        "issues": issues,
        "source": a,
        "render": b,
        "path": path,
    }


def compare_path(src, dst, start, noise, tol, timing, speed_tol, relative):
    """One global time shift per interval. No independent stretching of bad frames."""
    n = len(src)
    best = None
    for shift in range(-min(timing, n - 1), min(timing, n - 1) + 1):
        # Extend resting responses by zero, continuous paths by endpoint holds.
        def at(seq, i):
            if 0 <= i < n:
                return seq[i]
            return 0 if relative else seq[0 if i < 0 else -1]

        errors = []
        previous = None
        for i in range(min(0, -shift), max(n, n - shift)):
            a, b = at(src, i), at(dst, i + shift)
            if abs(a - b) > max(tol, 2 * noise):
                errors.append((i, "position"))
            if relative and min(abs(a), abs(b)) > noise and a * b < 0:
                errors.append((i, "opposite side"))
            if previous is not None:
                u, v = a - previous[0], b - previous[1]
                if min(abs(u), abs(v)) > 2 * noise and u * v < 0:
                    errors.append((i, "reversed motion"))
                if speed_tol is not None and abs(u - v) > speed_tol:
                    errors.append((i, "velocity"))
            previous = (a, b)
        score = (len(errors), abs(shift))
        if best is None or score < best[0]:
            best = (score, shift, errors)
    _, shift, errors = best
    return {
        "status": "FAIL" if errors else "PASS",
        "shift": shift,
        "first": start + max(0, min(n - 1, errors[0][0] + shift)) if errors else None,
        "issues": sorted({issue for _, issue in errors}),
    }


def complete_binding(value):
    return isinstance(value, dict) and all(
        text(value.get(k)) and value[k].strip().casefold() not in
        {"unknown", "unverified", "occluded", "未知", "未验证", "遮挡"}
        for k in ("actor", "action", "target")
    )


def check_detail_coverage(story, required):
    """Link local visual cues to every beat where their tracks need review."""
    details = set()
    for row in story["required"]:
        if "detail" in row:
            if not text(row["detail"]):
                raise ValueError(f"{row['id']}: describe the observable detail")
            details.add(row["id"])
    for beat in story["beats"]:
        first, last = beat["start"], beat["end"]
        ids = beat.get("details")
        if not isinstance(ids, list) or not all(text(i) for i in ids):
            raise ValueError(f"beat {first}-{last} needs detail IDs or [] after review")
        active = {name for name in details
                  if required[name][1] <= last and first <= required[name][2]}
        if len(set(ids)) != len(ids) or set(ids) != active:
            raise ValueError(f"beat {first}-{last}: expected detail IDs {sorted(active)}")
    if not details and not text(story.get("details_reason")):
        raise ValueError("explain why no local performance or effect tracks apply")


def inventory(story, require_relations=False, require_cues=False, *, legacy=False):
    total = story["total_frames"]
    if type(total) is not int or total < 1:
        raise ValueError("invalid duration")
    cursor = 1
    for beat in story["beats"]:
        a, b = beat["start"], beat["end"]
        if (
            type(a) is not int
            or type(b) is not int
            or a != cursor
            or b < a
            or not isinstance(beat["action"], str)
            or not beat["action"].strip()
        ):
            raise ValueError(f"gap, overlap or missing action at frame {cursor}")
        cursor = b + 1
    if cursor != total + 1:
        raise ValueError("story does not cover the full timeline")
    required = {}
    tracks = {}
    for row in story["required"]:
        name, kind, a, b = (row[k] for k in ("id", "kind", "start", "end"))
        if (
            not isinstance(name, str)
            or not name.strip()
            or name in required
            or kind
            not in ("gesture", "response", "visibility", "relation", "trajectory")
        ):
            raise ValueError("invalid or duplicate story requirement")
        if type(a) is not int or type(b) is not int or not 1 <= a <= b <= total:
            raise ValueError(f"invalid interval: {name}")
        if "risk" in row and not text(row["risk"]):
            raise ValueError(f"{name}: describe the specific area and failure to check")
        required[name] = (kind, a, b)
        if not legacy or "source" in row:
            if "render" in row or "source" not in row:
                raise ValueError(f"{name}: baseline must contain source only")
            try:
                check(dict(row, render=row["source"]))
                if "user_override" in row:
                    override = row["user_override"]
                    if (not isinstance(override, dict)
                            or not text(override.get("instruction"))
                            or set(override) != {"instruction", "expected"}):
                        raise ValueError("a user override needs instruction and expected only")
                    target = override["expected"]
                    check(dict(row, source=target, render=target))
            except (TypeError, KeyError, ValueError) as err:
                raise ValueError(f"{name}: invalid baseline ({err})") from err
        if kind == "relation":
            labels = row.get("source")
            if not isinstance(labels, list) or len(labels) != b - a + 1:
                raise ValueError(f"{name} needs a source label per frame in the story")
            tracks[name] = (a, b)
    if (
        require_relations
        or tracks
        or any("relations" in beat for beat in story["beats"])
    ):
        for beat in story["beats"]:
            ids = beat.get("relations")
            first, last = beat["start"], beat["end"]
            if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
                raise ValueError(
                    f"beat {first}-{last} needs relation IDs or [] after source review"
                )
            active = {
                name for name, (a, b) in tracks.items() if a <= last and first <= b
            }
            if len(ids) != len(set(ids)) or set(ids) != active:
                raise ValueError(
                    f"beat {first}-{last} relation IDs disagree with required intervals: {ids} vs {sorted(active)}"
                )
    if ("details_reason" in story or any("details" in beat for beat in story["beats"])
            or any("detail" in row for row in story["required"])):
        check_detail_coverage(story, required)
    if "identity_checks" in story or any("binding" in row for row in story["required"]):
        links = story.get("identity_checks")
        if not isinstance(links, list) or not all(text(i) for i in links):
            raise ValueError("list the identity_checks track IDs")
        bound = {row["id"] for row in story["required"] if "binding" in row}
        if len(links) != len(set(links)) or set(links) != bound:
            raise ValueError("identity_checks and bound tracks disagree")
        if not links and not text(story.get("identity_reason")):
            raise ValueError("explain why identity checks do not apply")
        for row in story["required"]:
            if row["id"] in bound and not complete_binding(row["binding"]):
                raise ValueError(f"{row['id']}: incomplete source binding")
    if not required:
        raise ValueError("empty story requirements")
    if require_cues or "cues" in story:
        cues = story.get("cues")
        if not isinstance(cues, list):
            raise ValueError("review viewer cues and provide cues or []")
        if not cues and not legacy and not text(story.get("cues_reason")):
            raise ValueError("explain empty cues in cues_reason")
        for cue in cues:
            if not isinstance(cue, dict):
                raise TypeError("invalid cue")
            effect, first, last, ids = (
                cue[k] for k in ("effect", "start", "end", "evidence")
            )
            if (
                not isinstance(effect, str)
                or not effect.strip()
                or type(first) is not int
                or type(last) is not int
                or not 1 <= first <= last <= total
            ):
                raise ValueError("invalid cue effect or interval")
            if not isinstance(ids, list) or not ids:
                raise ValueError(f"{effect} needs observed evidence")
            for name in ids:
                if not isinstance(name, str) or name not in required:
                    raise ValueError(f"unknown cue evidence: {name}")
                _, a, b = required[name]
                if last < a or b < first:
                    raise ValueError(f"{name} outside cue interval for {effect}")
    return required


CONTROL = ("source", "noise", "tolerance", "timing", "speed_tolerance")


def evaluate(
    events, story=None, require_relations=False, require_cues=False, *, legacy=False
):
    if (require_relations or require_cues) and story is None:
        raise ValueError("coverage checks need a story")
    expected = (
        inventory(story, require_relations, require_cues, legacy=legacy)
        if story is not None
        else {}
    )
    baseline = {row["id"]: row for row in story["required"]} if story else {}
    if not isinstance(events, list) or not events:
        raise ValueError("missing event inventory")
    results = {}
    for ev in events:
        name = ev["id"]
        if not text(name) or name in results:
            raise ValueError("missing or duplicate ID")
        if story is not None:
            if (
                name not in expected
                or tuple(ev.get(k) for k in ("kind", "start", "end")) != expected[name]
            ):
                results[name] = {
                    "status": "FAIL",
                    "reason": "event absent from story or kind/interval changed",
                }
                continue
            row = baseline[name]
            if "user_override" in ev:
                results[name] = {"status": "FAIL", "reason": "render cannot set a target"}
                continue
            if "binding" in row:
                seen = ev.get("observed_binding")
                if not complete_binding(seen):
                    results[name] = {"status": "UNVERIFIED", "reason": "missing or uncertain observed binding"}
                    continue
                mismatch = [k for k in ("actor", "action", "target") if seen[k] != row["binding"][k]]
                if mismatch:
                    results[name] = {"status": "FAIL", "reason": "action binding mismatch", "fields": mismatch}
                    continue
            if "source" in row:
                frozen = {k: row[k] for k in CONTROL if k in row}
                conflicts = [
                    k
                    for k in CONTROL
                    if k in ev
                    and (k not in frozen or json.dumps(ev[k]) != json.dumps(frozen[k]))
                ]
                if conflicts:
                    results[name] = {
                        "status": "FAIL",
                        "reason": "baseline changed",
                        "fields": conflicts,
                    }
                    continue
                if "user_override" in row:
                    frozen["source"] = row["user_override"]["expected"]
                ev = dict(ev, **frozen)
        try:
            results[name] = check(ev)
            if "user_override" in baseline.get(name, {}):
                results[name]["compared_to"] = "user_override"
        except (ValueError, KeyError, TypeError) as err:
            results[name] = {"status": "UNVERIFIED", "reason": str(err)}
    for name in expected.keys() - results.keys():
        results[name] = {"status": "FAIL", "reason": "required event omitted"}
    return results


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as inp:
        for chunk in iter(lambda: inp.read(1048576), b""):
            sha.update(chunk)
    return sha.hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def risk_tracks(story):
    return {row["id"]: {k: row[k] for k in ("start", "end", "risk")}
            for row in story["required"] if "risk" in row}


def review_risks(story, review):
    expected = risk_tracks(story)
    observed = review.get("risk_reviews", {})
    if not isinstance(observed, dict):
        raise ValueError("risk_reviews must map track IDs to review records")
    if set(observed) != set(expected):
        missing = sorted(expected.keys() - observed.keys())
        extra = sorted(observed.keys() - expected.keys())
        raise ValueError(f"risk review coverage: missing {missing}, unexpected {extra}")
    failed = []
    for name, track in expected.items():
        item = observed[name]
        if not isinstance(item, dict) or any(
            type(item.get(k)) is not int or item[k] != track[k] for k in ("start", "end")
        ):
            raise ValueError(f"{name}: risk review interval missing or changed")
        if not all(text(item.get(k)) for k in ("close_up", "playback", "evidence")):
            raise ValueError(f"{name}: missing close-up, playback or evidence")
        if item.get("status") == "FAIL":
            failed.append(name)
        elif item.get("status") != "PASS":
            raise ValueError(f"{name}: risk review unresolved")
    return failed


def review_results(story, review, hashes):
    if review.get("hashes") != hashes:
        raise ValueError(
            "review does not match the baseline, observations, or rendered media"
        )
    rows = review["beats"]
    if not isinstance(rows, list) or len(rows) != len(story["beats"]):
        raise ValueError("review coverage incomplete")
    failures = []
    for expected, row in zip(story["beats"], rows):
        if any(expected[k] != row[k] for k in ("start", "end")):
            raise ValueError("review interval changed")
        if not all(
            text(row.get(k)) for k in ("source_observation", "render_observation")
        ):
            raise ValueError("supply separate source and render observations")
        if row.get("status") == "FAIL":
            failures.append(row["start"])
        elif row.get("status") != "PASS":
            raise ValueError(f"review unresolved at {row['start']}")
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("events", nargs="?", type=Path)
    for key in ("story", "freeze", "lock", "review", "reference", "audio", "render"):
        parser.add_argument("--" + key, type=Path)
    for key in ("preflight", "relations", "cues", "legacy"):
        parser.add_argument("--" + key, action="store_true")
    args = parser.parse_args()
    if (
        args.relations or args.cues or args.preflight or args.lock or args.freeze
    ) and not args.story:
        parser.error("use --story for inventory checks")
    if (
        args.freeze
        and not args.preflight
        or args.lock
        and args.preflight
        or args.review
        and not args.lock
    ):
        parser.error(
            "use --freeze with --preflight, --lock with events, --review with --lock"
        )
    if not args.preflight and not args.events:
        parser.error("expected an observations file")
    if args.legacy and (args.lock or args.freeze or args.cues or args.relations):
        parser.error("legacy diagnostics cannot freeze or accept a run")
    if args.legacy:
        print("LEGACY DIAGNOSTIC: missing baselines not verified", file=sys.stderr)
    strict = bool(args.lock or args.freeze)
    if strict and not args.reference:
        parser.error("supply --reference to identify the source")
    story = read(args.story) if args.story else None
    if args.story and not isinstance(story, dict):
        raise ValueError("invalid story")
    if strict:
        hashes = {
            key: digest(getattr(args, key))
            for key in ("story", "reference", "audio")
            if getattr(args, key)
        }
    if args.preflight:
        n = len(
            inventory(
                story, args.relations or strict, args.cues or strict, legacy=args.legacy
            )
        )
        if args.freeze:
            if "identity_checks" not in story:
                raise ValueError("new baselines need identity_checks or [] with identity_reason")
            if not all("details" in beat for beat in story["beats"]):
                raise ValueError("review local details for each beat before freezing a new baseline")
            with args.freeze.open("x", encoding="utf8") as out:
                json.dump(hashes, out, indent=2)
        print(
            json.dumps(
                {
                    "coverage": "source annotations",
                    "requirements": n,
                    "risk_tracks": risk_tracks(story),
                    "frozen": bool(args.freeze),
                }
            )
        )
        return 0
    if args.lock and hashes != read(args.lock):
        raise ValueError("story, reference, or soundtrack differs from frozen revision")
    results = evaluate(
        read(args.events),
        story,
        args.relations or strict,
        args.cues or strict,
        legacy=args.legacy,
    )
    states = {item["status"] for item in results.values()}
    if args.lock:
        if not args.render:
            raise ValueError("supply --render for review")
        hashes.update(events=digest(args.events), render=digest(args.render))
        if not args.review:
            print(
                json.dumps(
                    {"checks": results, "review": "UNVERIFIED", "hashes": hashes,
                     "risk_tracks": risk_tracks(story)},
                    ensure_ascii=False,
                )
            )
            return 1 if "FAIL" in states else 2
        review = read(args.review)
        failed = review_results(story, review, hashes)
        failed_risks = review_risks(story, review)
        if failed or failed_risks:
            states.add("FAIL")
        results = {"checks": results, "review_failed_beats": failed,
                   "review_failed_risks": failed_risks}
    print(json.dumps(results, indent=2, ensure_ascii=False))
    return 1 if "FAIL" in states else 2 if "UNVERIFIED" in states else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (
        OSError,
        ValueError,
        TypeError,
        IndexError,
        KeyError,
        AttributeError,
        OverflowError,
    ) as exc:
        print(json.dumps({"status": "UNVERIFIED", "reason": str(exc)}))
        sys.exit(2)
