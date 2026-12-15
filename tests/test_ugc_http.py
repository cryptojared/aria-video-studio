"""HTTP surface for the same JSON contract. Skips when FastAPI is not installed."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

try:
    from fastapi.testclient import TestClient
    from app.main import app
except Exception:  # noqa: BLE001 — optional dependency in this repo's editor-only env
    TestClient = None
    app = None

CLIPS = ROOT / "fixtures" / "ugc" / "clips"


@unittest.skipUnless(app is not None, "fastapi is not installed")
class TestUgcHttp(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_contract_document(self):
        response = self.client.get("/api/ugc/contract")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["contract"], "aria.ugc.v1")
        self.assertIn("POST /api/ugc/run", body["http"])

    def test_orient_returns_409_with_the_blocker_flag(self):
        response = self.client.post("/api/ugc/orient", json={
            "contract": "aria.ugc.v1",
            "job": {
                "brand": "Northstar",
                "brief_id": "BRF-220",
                "orientation": "16:9",
                "shots": ["Hook 1A"],
            },
            "clips_dir": str(CLIPS),
        })
        self.assertEqual(response.status_code, 409)
        body = response.json()
        self.assertEqual(body["step"], "orient")
        self.assertFalse(body["orientation_ok"])
        self.assertEqual(body["flags"][0]["code"], "ORIENTATION_MISMATCH")
        self.assertEqual(body["flags"][0]["detected"], "9:16")
        self.assertIn("DO NOT DELIVER", body["banner"])

    def test_run_returns_422_when_a_shot_is_missing(self):
        response = self.client.post("/api/ugc/run", json={
            "contract": "aria.ugc.v1",
            "job": {
                "brand": "Northstar",
                "brief_id": "BRF-HTTP",
                "orientation": "16:9",
                "shots": ["#2 Open lid", "4 CTA"],
            },
            "clips_dir": str(CLIPS),
            "out_dir": str(ROOT / "ugc-deliverables"),
        })
        self.assertEqual(response.status_code, 422)
        body = response.json()
        self.assertTrue(body["orientation_ok"])
        self.assertFalse(body["deliverable_ready"])
        self.assertTrue(body["checklist_path"].endswith("BRF-HTTP/checklist.json"))

    def test_health_advertises_the_contract(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["ugc_contract"], "aria.ugc.v1")


if __name__ == "__main__":
    unittest.main()
