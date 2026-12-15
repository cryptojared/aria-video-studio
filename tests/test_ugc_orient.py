"""Orientation check: portrait vs landscape, fixture probes, and the loud mismatch gate."""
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

from ugc_contract import classify_orientation, probe_media  # noqa: E402
from ugc_make_fixtures import generate  # noqa: E402
from ugc_orient import run as orient_run  # noqa: E402

PY = sys.executable
ORIENT = SCRIPTS / "ugc_orient.py"


def _job(orientation: str, shots: list, clips_dir: Path) -> dict:
    return {
        "contract": "aria.ugc.v1",
        "job": {
            "brand": "Northstar",
            "brief_id": "BRF-ORIENT",
            "orientation": orientation,
            "shots": shots,
        },
        "clips_dir": str(clips_dir),
    }


class TestClassifyOrientation(unittest.TestCase):
    def test_portrait_is_vertical(self):
        self.assertEqual(classify_orientation(1080, 1920), "9:16")
        self.assertEqual(classify_orientation(270, 480), "9:16")

    def test_landscape_is_horizontal(self):
        self.assertEqual(classify_orientation(1920, 1080), "16:9")
        self.assertEqual(classify_orientation(480, 270), "16:9")

    def test_square_matches_neither_brief(self):
        self.assertEqual(classify_orientation(1080, 1080), "1:1")

    def test_unknown_when_dimensions_missing(self):
        self.assertEqual(classify_orientation(0, 1920), "unknown")


class TestFixtureProbes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clips = generate()

    def test_vertical_fixture(self):
        meta = probe_media(str(self.clips / "1A Hook v2.mp4"))
        self.assertEqual(meta["orientation"], "9:16")
        self.assertGreater(meta["height"], meta["width"])
        self.assertGreater(meta["duration"], 0)

    def test_horizontal_fixture(self):
        meta = probe_media(str(self.clips / "2 Open lid v1.mp4"))
        self.assertEqual(meta["orientation"], "16:9")
        self.assertGreater(meta["width"], meta["height"])

    def test_still_fixture_is_portrait(self):
        meta = probe_media(str(self.clips / "3 Hero still.png"))
        self.assertEqual(meta["orientation"], "9:16")
        self.assertEqual(meta["width"], 270)
        self.assertEqual(meta["height"], 480)


class TestOrientGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clips = generate()

    def test_landscape_brief_flags_vertical_hook(self):
        """The failure mode: a 16:9 brief whose talking head was shot 9:16."""
        result = orient_run(_job("16:9", ["Hook 1A", "#2 Open lid"], self.clips))
        by_shot = {row["shot"]: row for row in result["matches"]}
        self.assertEqual(by_shot["Hook 1A"]["orientation_flag"], "MISMATCH")
        self.assertEqual(by_shot["Hook 1A"]["probe"]["orientation"], "9:16")
        self.assertEqual(by_shot["#2 Open lid"]["orientation_flag"], "OK")
        self.assertFalse(result["orientation_ok"])
        self.assertFalse(result["ok"])
        self.assertTrue(result["banner"].startswith("!" * 60))
        self.assertIn("ORIENTATION MISMATCH -- DO NOT DELIVER", result["banner"])
        self.assertIn("Hook 1A", result["banner"])
        codes = [flag["code"] for flag in result["flags"]]
        self.assertEqual(codes, ["ORIENTATION_MISMATCH"])
        self.assertEqual(result["flags"][0]["level"], "blocker")
        self.assertEqual(result["flags"][0]["expected"], "16:9")
        self.assertEqual(result["flags"][0]["detected"], "9:16")

    def test_vertical_brief_flags_horizontal_broll(self):
        result = orient_run(_job("9:16", ["Hook 1A", "#2 Open lid"], self.clips))
        by_shot = {row["shot"]: row for row in result["matches"]}
        self.assertEqual(by_shot["Hook 1A"]["orientation_flag"], "OK")
        self.assertEqual(by_shot["#2 Open lid"]["orientation_flag"], "MISMATCH")
        self.assertEqual(by_shot["#2 Open lid"]["probe"]["orientation"], "16:9")
        self.assertIn("2 Open lid v1.mp4", result["banner"])

    def test_matching_orientation_is_quiet(self):
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / "2 Open lid v1.mp4"
            dest.write_bytes((self.clips / "2 Open lid v1.mp4").read_bytes())
            result = orient_run(_job("16:9", ["#2 Open lid"], Path(temp)))
        self.assertTrue(result["orientation_ok"])
        self.assertTrue(result["ok"])
        self.assertIsNone(result["banner"])
        self.assertEqual(result["flags"], [])
        self.assertEqual(result["matches"][0]["orientation_flag"], "OK")

    def test_square_clip_is_a_mismatch_for_both_briefs(self):
        with tempfile.TemporaryDirectory() as temp:
            square = Path(temp) / "9 Square.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-f", "lavfi", "-i", "color=c=red:s=64x64:d=0.2:r=30",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast",
                    str(square),
                ],
                check=True,
            )
            for expected in ("9:16", "16:9"):
                result = orient_run(_job(expected, ["9 Square"], Path(temp)))
                self.assertEqual(result["matches"][0]["probe"]["orientation"], "1:1")
                self.assertEqual(result["matches"][0]["orientation_flag"], "MISMATCH")
                self.assertFalse(result["orientation_ok"])

    def test_cli_exit_code_and_stderr_banner(self):
        with tempfile.TemporaryDirectory() as temp:
            request = Path(temp) / "job.json"
            output = Path(temp) / "orient.json"
            request.write_text(json.dumps(_job("16:9", ["Hook 1A"], self.clips)), encoding="utf-8")
            proc = subprocess.run(
                [PY, str(ORIENT), "--in", str(request), "--out", str(output)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 2)
            self.assertIn("ORIENTATION MISMATCH -- DO NOT DELIVER", proc.stderr)
            self.assertEqual(proc.stdout, "")
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(payload["contract"], "aria.ugc.v1")
            self.assertEqual(payload["step"], "orient")
            self.assertFalse(payload["orientation_ok"])

    def test_cli_exit_zero_when_orientation_matches(self):
        with tempfile.TemporaryDirectory() as temp:
            only = Path(temp) / "clips"
            only.mkdir()
            (only / "2 Open lid v1.mp4").write_bytes((self.clips / "2 Open lid v1.mp4").read_bytes())
            request = Path(temp) / "job.json"
            request.write_text(json.dumps(_job("16:9", ["#2 Open lid"], only)), encoding="utf-8")
            proc = subprocess.run(
                [PY, str(ORIENT), "--in", str(request), "--out", "-"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stderr, "")
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["orientation_ok"])


if __name__ == "__main__":
    unittest.main()
