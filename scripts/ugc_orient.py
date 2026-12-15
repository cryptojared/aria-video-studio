#!/usr/bin/env python3
"""
Step 2 — check every matched clip against the brief orientation.

Portrait (height > width) satisfies 9:16. Landscape satisfies 16:9.
Square matches neither. A mismatch is a blocker: exit 2, HTTP 409, and a
banner on stderr that starts with 'ORIENTATION MISMATCH -- DO NOT DELIVER'.

Accepts an ingest result, or a raw job + clips_dir (ingest runs first).

  python3 scripts/ugc_orient.py --in ingest.json --out orient.json
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from ugc_contract import (  # noqa: E402
    CONTRACT,
    apply_orientation,
    cli_main,
    orientation_banner,
)
from ugc_ingest import run as ingest_run  # noqa: E402


def run(payload: dict) -> dict:
    source = payload if payload.get("matches") is not None else ingest_run(payload)
    if source.get("errors"):
        failed = dict(source)
        failed["step"] = "orient"
        return failed
    matches, flags, orientation_ok = apply_orientation(source["job"], source["matches"])
    banner = orientation_banner(source["job"], flags)
    return {
        "contract": CONTRACT,
        "step": "orient",
        "ok": orientation_ok and not source.get("errors"),
        "orientation_ok": orientation_ok,
        "deliverable_ready": False,
        "banner": banner,
        "job": source["job"],
        "clips_dir": source.get("clips_dir"),
        "out_dir": source.get("out_dir"),
        "roughcut": source.get("roughcut"),
        "matches": matches,
        "unmatched_files": source.get("unmatched_files") or [],
        "warnings": list(source.get("warnings") or []),
        "errors": list(source.get("errors") or []),
        "flags": flags,
    }


def main(argv: list[str] | None = None) -> int:
    return cli_main("orient", run, argv)


if __name__ == "__main__":
    sys.exit(main())
