"""Ingest matching, deliverable folders, checklist, and the optional rough cut."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

from ugc_contract import match_shots, parse_job, probe_media  # noqa: E402
from ugc_make_fixtures import generate  # noqa: E402
from ugc_pipeline import run as pipeline_run  # noqa: E402

PY = sys.executable
PIPELINE = SCRIPTS / "ugc_pipeline.py"


def _shots():
    return parse_job({
        "job": {
            "brand": "Northstar",
            "brief_id": "BRF-220",
            "orientation": "16:9",
            "shots": ["Hook 1A", "#2 Open lid", "3 Hero still", "4 CTA"],
        }
    })["shots"]


class TestMatch(unittest.TestCase):
    def test_filename_prefers_higher_take_and_leaves_the_other_as_alternate(self):
        files = [
            Path("1A Hook v1.mp4"),
            Path("1A Hook v2.mp4"),
            Path("2 Open lid v1.mp4"),
            Path("3 Hero still.png"),
        ]
        matches, unmatched, _warnings = match_shots(_shots(), files)
        hook = matches[0]
        self.assertEqual(hook["status"], "matched")
        self.assertEqual(hook["filename"], "1A Hook v2.mp4")
        self.assertEqual(hook["match_method"], "filename")
        self.assertEqual(hook["confidence"], "high")
        self.assertEqual(hook["role"], "hook")
        self.assertEqual(hook["kind"], "talking_head")
        self.assertEqual(hook["alternates"], ["1A Hook v1.mp4"])
        self.assertEqual(matches[1]["filename"], "2 Open lid v1.mp4")
        self.assertEqual(matches[1]["kind"], "broll")
        self.assertEqual(matches[1]["role"], "body")
        self.assertEqual(matches[2]["kind"], "still")
        self.assertEqual(matches[3]["status"], "missing")
        self.assertEqual(unmatched, [])

    def test_lettered_shot_does_not_steal_a_different_letter(self):
        files = [Path("2 Open lid v1.mp4"), Path("2B blooper.mp4")]
        shots = parse_job({
            "job": {
                "brand": "Northstar",
                "brief_id": "BRF-220",
                "orientation": "16:9",
                "shots": ["#2 Open lid"],
            }
        })["shots"]
        matches, unmatched, _warnings = match_shots(shots, files)
        self.assertEqual(matches[0]["filename"], "2 Open lid v1.mp4")
        self.assertEqual(unmatched[0]["filename"], "2B blooper.mp4")

    def test_numbered_extra_does_not_fill_a_different_shot(self):
        files = [Path("1A Hook v2.mp4"), Path("2 Open lid v1.mp4")]
        shots = parse_job({
            "job": {
                "brand": "Northstar",
                "brief_id": "BRF-220",
                "orientation": "16:9",
                "shots": ["#2 Open lid", "4 CTA"],
            }
        })["shots"]
        matches, unmatched, _warnings = match_shots(shots, files)
        self.assertEqual(matches[0]["filename"], "2 Open lid v1.mp4")
        self.assertEqual(matches[1]["status"], "missing")
        self.assertEqual(unmatched[0]["filename"], "1A Hook v2.mp4")

    def test_order_fallback_is_low_confidence(self):
        files = [Path("a first.mp4"), Path("b second.mp4")]
        shots = parse_job({
            "job": {
                "brand": "Northstar",
                "brief_id": "BRF-220",
                "orientation": "9:16",
                "shots": ["Intro", "Outro"],
            }
        })["shots"]
        matches, unmatched, warnings = match_shots(shots, files)
        self.assertEqual([row["filename"] for row in matches], ["a first.mp4", "b second.mp4"])
        self.assertTrue(all(row["match_method"] == "order" for row in matches))
        self.assertTrue(all(row["needs_review"] for row in matches))
        self.assertEqual(unmatched, [])
        self.assertTrue(any("order match" in note for note in warnings))

    def test_hash_prefix_and_phrase_only_file(self):
        files = [Path("Open lid.mp4")]
        shots = parse_job({
            "job": {
                "brand": "Acme",
                "brief_id": "B",
                "orientation": "9:16",
                "shots": ["#2 Open lid"],
            }
        })["shots"]
        matches, _unmatched, _warnings = match_shots(shots, files)
        self.assertEqual(matches[0]["match_method"], "phrase")
        self.assertEqual(matches[0]["filename"], "Open lid.mp4")


class TestPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clips = generate()

    def _run(self, clips: Path, orientation: str, shots: list, roughcut: bool = False) -> dict:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        out = Path(self._tmp.name) / "out"
        return pipeline_run({
            "contract": "aria.ugc.v1",
            "job": {
                "brand": "Northstar",
                "brief_id": "BRF-220",
                "orientation": orientation,
                "shots": shots,
            },
            "clips_dir": str(clips),
            "out_dir": str(out),
            "roughcut": roughcut,
        })

    def test_sample_brief_checklist_and_folders(self):
        result = self._run(
            self.clips, "16:9",
            ["Hook 1A", "#2 Open lid", "3 Hero still", "4 CTA"],
        )
        self.assertEqual(result["step"], "pipeline")
        self.assertEqual(result["steps_run"], ["ingest", "orient", "organize"])
        self.assertFalse(result["deliverable_ready"])
        self.assertFalse(result["orientation_ok"])
        self.assertIsNone(result["roughcut"])
        brief = Path(result["brief_dir"])
        self.assertTrue((brief / "talking-head" / "01_hook-1a_v2.mp4").is_file())
        self.assertTrue((brief / "b-roll" / "02_2-open-lid_v1.mp4").is_file())
        self.assertTrue((brief / "stills" / "03_3-hero-still.png").is_file())
        self.assertFalse((brief / "talking-head" / "01_hook-1a_v1.mp4").exists())
        checklist = json.loads((brief / "checklist.json").read_text(encoding="utf-8"))
        self.assertEqual(checklist["summary"]["present"], 3)
        self.assertEqual(checklist["summary"]["missing"], 1)
        self.assertEqual(checklist["summary"]["orientation_mismatches"], 2)
        self.assertEqual(checklist["shots"][3]["status"], "missing")
        self.assertEqual(checklist["shots"][1]["orientation_flag"], "OK")
        self.assertEqual(result["checklist"], checklist)

    def test_clean_landscape_shot_is_delivery_ready(self):
        with tempfile.TemporaryDirectory() as temp:
            clips = Path(temp) / "clips"
            clips.mkdir()
            (clips / "2 Open lid v1.mp4").write_bytes((self.clips / "2 Open lid v1.mp4").read_bytes())
            result = self._run(clips, "16:9", ["#2 Open lid"])
        self.assertTrue(result["deliverable_ready"])
        self.assertTrue(result["ok"])
        self.assertEqual(result["checklist"]["summary"]["orientation_mismatches"], 0)

    def test_cli_exit_2_on_vertical_footage_for_landscape_brief(self):
        with tempfile.TemporaryDirectory() as temp:
            request = {
                "contract": "aria.ugc.v1",
                "job": {
                    "brand": "Northstar",
                    "brief_id": "BRF-220",
                    "orientation": "16:9",
                    "shots": ["Hook 1A"],
                },
                "clips_dir": str(self.clips),
                "out_dir": str(Path(temp) / "out"),
            }
            req = Path(temp) / "job.json"
            req.write_text(json.dumps(request), encoding="utf-8")
            proc = subprocess.run(
                [PY, str(PIPELINE), "--in", str(req), "--out", "-"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 2)
            self.assertIn("DO NOT DELIVER", proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["matches"][0]["folder"], "talking-head")

    def test_cli_exit_3_when_a_shot_is_missing(self):
        with tempfile.TemporaryDirectory() as temp:
            clips = Path(temp) / "clips"
            clips.mkdir()
            (clips / "2 Open lid v1.mp4").write_bytes((self.clips / "2 Open lid v1.mp4").read_bytes())
            request = {
                "contract": "aria.ugc.v1",
                "job": {
                    "brand": "Northstar",
                    "brief_id": "BRF-220",
                    "orientation": "16:9",
                    "shots": ["#2 Open lid", "4 CTA"],
                },
                "clips_dir": str(clips),
                "out_dir": str(Path(temp) / "out"),
            }
            req = Path(temp) / "job.json"
            req.write_text(json.dumps(request), encoding="utf-8")
            proc = subprocess.run(
                [PY, str(PIPELINE), "--in", str(req), "--out", "-"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 3, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertFalse(payload["deliverable_ready"])
            self.assertTrue(payload["orientation_ok"])

    def test_roughcut_hooks_then_body_on_the_brief_canvas(self):
        result = self._run(
            self.clips, "16:9",
            ["Hook 1A", "#2 Open lid", "3 Hero still"],
            roughcut=True,
        )
        self.assertEqual(result["steps_run"], ["ingest", "orient", "organize", "roughcut"])
        rough = result["roughcut"]
        self.assertEqual([seg["shot"] for seg in rough["segments"]], [
            "Hook 1A", "#2 Open lid", "3 Hero still",
        ])
        self.assertEqual([seg["role"] for seg in rough["segments"]], ["hook", "body", "body"])
        self.assertEqual(rough["canvas"], {"width": 1280, "height": 720, "orientation": "16:9"})
        self.assertTrue(Path(rough["path"]).is_file())
        probed = probe_media(rough["path"])
        self.assertEqual((probed["width"], probed["height"]), (1280, 720))
        self.assertGreater(probed["duration"], 2.0)


if __name__ == "__main__":
    unittest.main()
