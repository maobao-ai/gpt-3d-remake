"""Run with python -B -m unittest discover -s evals -v. No user scenes or network needed."""

import json
import shutil
import subprocess as sp
import sys
import tempfile
import unittest
import wave
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import check_events as gate


def story_for(kind, seq):
    n = len(seq)
    row = {"id": "focus", "kind": kind, "start": 1, "end": n, "source": seq}
    if kind in ("trajectory", "response"):
        row.update(noise=0, tolerance=0, timing=0)
    beat = {
        "start": 1,
        "end": n,
        "action": "visual change",
        "relations": ["focus"] if kind == "relation" else [],
    }
    return {
        "total_frames": n,
        "beats": [beat],
        "required": [row],
        "cues": [{"effect": "attention", "start": 1, "end": n, "evidence": ["focus"]}],
    }


def capture(story):
    return [
        {
            "id": r["id"],
            "kind": r["kind"],
            "start": r["start"],
            "end": r["end"],
            "render": r["source"][:],
        }
        for r in story["required"]
    ]


class Evidence(unittest.TestCase):
    def test_all_baselines(self):
        for k in ("visibility", "gesture", "relation", "trajectory", "response"):
            with self.subTest(kind=k):
                s = story_for(
                    k, [0, 1, 0] if k in ("response", "trajectory") else ["A", "B", "A"]
                )
                e = capture(s)
                self.assertEqual(gate.evaluate(e, s)["focus"]["status"], "PASS")
                e[0]["source"] = e[0]["render"] = [e[0]["render"][0]] * 3
                self.assertEqual(gate.evaluate(e, s)["focus"]["status"], "FAIL")
                del s["required"][0]["source"]
                with self.assertRaises(ValueError):
                    gate.evaluate(e, s)

    def test_reverse_midway(self):
        s = story_for("response", [0, 1, 3, 2, 1, 0])
        e = capture(s)
        e[0]["render"][3] = -2
        r = gate.evaluate(e, s)["focus"]
        self.assertEqual(r["status"], "FAIL")
        self.assertEqual(r["path"]["first"], 4)

    def test_velocity(self):
        s = story_for("trajectory", [1, 3, 4, 8])
        s["required"][0].update(tolerance=2, speed_tolerance=0.5)
        e = capture(s)
        e[0]["render"][2] = 6
        self.assertIn("velocity", gate.evaluate(e, s)["focus"]["issues"])

    def test_timing_and_tolerance(self):
        s = story_for("response", [0, 0, 1, 3, 2, 0, 0])
        s["required"][0]["timing"] = 1
        e = capture(s)
        e[0]["render"] = [0, 0, 0, 1, 3, 2, 0]
        self.assertEqual(gate.evaluate(e, s)["focus"]["status"], "PASS")
        e[0]["timing"] = 3
        self.assertEqual(gate.evaluate(e, s)["focus"]["status"], "FAIL")

    def test_occlusion_and_holds(self):
        for x, y in [
            ("hold", "released"),
            ("released", "hold"),
            ("behind", "in front"),
        ]:
            s = story_for("relation", ["hold", x, "hold"])
            e = capture(s)
            e[0]["render"][1] = y
            self.assertEqual(gate.evaluate(e, s)["focus"]["status"], "FAIL")
            e[0]["render"][1] = None
            self.assertEqual(gate.evaluate(e, s)["focus"]["status"], "UNVERIFIED")
            s["beats"][0]["relations"] = []
            with self.assertRaises(ValueError):
                gate.inventory(s)

    def test_no_forced_story(self):
        s = story_for("visibility", ["dark", "lit"])
        s["cues"] = []
        with self.assertRaises(ValueError):
            gate.inventory(s, True, True)
        s["cues_reason"] = "material turntable, no narrative reveal"
        gate.inventory(s, True, True)
        s["cues"] = [
            {"effect": "shift", "start": 1, "end": 2, "evidence": ["undefined"]}
        ]
        with self.assertRaises(ValueError):
            gate.inventory(s, True, True)

    def test_freeze_and_review(self):
        with tempfile.TemporaryDirectory() as work:

            def cli(*args, status=0):
                p = sp.run(
                    [
                        sys.executable,
                        "-B",
                        str(SCRIPTS / "check_events.py"),
                        "--story",
                        "s.json",
                        "--reference",
                        "ref",
                        *args,
                    ],
                    cwd=work,
                    capture_output=True,
                    check=False,
                )
                self.assertEqual(p.returncode, status, p.stdout + p.stderr)
                return json.loads(p.stdout)

            d = Path(work)
            s = story_for("gesture", ["hold", "turn"])
            s.update(identity_checks=[], identity_reason="single camera turn",
                     details_reason="no separate local change in this clip")
            s["beats"][0]["details"] = []
            for k, v in [
                ("s.json", s),
                ("e.json", capture(s)),
                ("ref", "source"),
                ("render", "video"),
            ]:
                (d / k).write_text(json.dumps(v), "utf8")
            cli("--preflight", "--freeze", "lock")
            cli("--preflight", "--freeze", "lock", status=2)
            args = ["e.json", "--lock", "lock", "--render", "render"]
            review = cli(*args, status=2)
            review["beats"] = [
                {
                    "start": 1,
                    "end": 2,
                    "source_observation": "hold then turn",
                    "render_observation": "turn follows hold",
                    "status": "PASS",
                }
            ]
            args += ["--review", "r.json"]
            (d / "r.json").write_text(json.dumps(review), "utf8")
            cli(*args)
            review["beats"][0]["status"] = "FAIL"
            (d / "r.json").write_text(json.dumps(review), "utf8")
            cli(*args, status=1)
            (d / "render").write_text("revision", "utf8")
            cli(*args, status=2)
            (d / "s.json").write_text("{}", "utf8")
            cli(*args, status=2)


@unittest.skipUnless(
    shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg tools unavailable"
)
class Media(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import numpy as np
        import verify_delivery

        cls.verify = staticmethod(verify_delivery.verify)
        cls.compare = staticmethod(verify_delivery.compare)
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.base = Path(folder.name)
        raw = np.random.default_rng(42).integers(-8000, 8001, 44100, dtype="<i2")
        raw[:4096] = 0
        cls.sound = np.stack([raw, -raw], axis=1)

        def ff(*args):
            sp.run(
                ["ffmpeg", "-nostdin", "-v", "error", "-y", *args],
                cwd=cls.base,
                check=True,
            )

        ff(
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=192x108:r=24000/1001",
            "-frames:v",
            "24",
            "-an",
            "-c:v",
            "libx264",
            "src.mp4",
        )
        for name, samples in [
            ("full", cls.sound),
            ("late", np.roll(cls.sound, 4410, axis=0)),
            ("silent", cls.sound * 0),
        ]:
            with wave.open(str(cls.base / (name + ".wav")), "wb") as out:
                out.setparams((2, 2, 44100, 0, "NONE", "NONE"))
                out.writeframes(samples.tobytes())
            ff(
                "-i",
                "src.mp4",
                "-i",
                name + ".wav",
                "-map",
                "0:v",
                "-map",
                "1:a",
                "-c",
                "copy",
                name + ".mov",
            )
        ff(
            "-i",
            "src.mp4",
            "-vf",
            "trim=end_frame=12,tpad=stop=12:stop_mode=clone",
            "-c:v",
            "libx264",
            "hold.mp4",
        )

    def test_external_overrides_embedded(self):
        import numpy as np

        for name in ("full.mov", "late.mov", "silent.mov", "src.mp4"):
            out = self.base / (name + "-analysis")
            cmd = [
                sys.executable,
                "-B",
                str(SCRIPTS / "extract_av_and_beats.py"),
                "--video",
                name,
                "--out-dir",
                str(out),
            ]
            if name != "full.mov":
                cmd += ["--audio", "full.wav"]
            sp.run(cmd, cwd=self.base, check=True, stdout=sp.PIPE)
            with wave.open(str(out / "ref_audio.wav"), "rb") as f:
                np.testing.assert_array_equal(
                    np.frombuffer(f.readframes(f.getnframes()), dtype="<i2").reshape(
                        -1, 2
                    ),
                    self.sound,
                )
            info = json.loads((out / "audio_peaks.json").read_text("utf8"))
            self.assertEqual(info["metadata"]["fps_fraction"], "24000/1001")

    def test_delay(self):
        ref = self.base / "full.mov"
        self.assertEqual(self.verify(ref, ref)["status"], "PASS")
        self.assertIn(
            "audio offset", self.verify(ref, self.base / "late.mov")["issues"]
        )

    def test_still_frames(self):
        ref = self.base / "src.mp4"
        self.assertEqual(self.verify(ref, ref)["status"], "PASS")
        self.assertEqual(
            self.verify(ref, self.base / "hold.mp4")["status"], "UNVERIFIED"
        )

    def test_comparison(self):
        ref = self.base / "src.mp4"
        self.compare(ref, ref, self.base / "pair.mp4", 2, 14)


if __name__ == "__main__":
    unittest.main()
