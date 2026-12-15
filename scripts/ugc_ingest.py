#!/usr/bin/env python3
"""
Step 1 — ingest raw clips and match each to a brief shot.

Filename convention: shot number + short phrase + version
('1A Hook v2.mp4', '#2 Open lid.mov'). A numbered clip is never used to fill a
different shot. Files with no shot number can fill leftover shots in folder
order, at low confidence, and that match is not delivery-ready.

  python3 scripts/ugc_ingest.py --in job.json --out ingest.json

Stdout is JSON only. Exit 0 when the folder was read, 1 on contract errors.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from ugc_contract import (  # noqa: E402
    CONTRACT,
    cli_main,
    list_media,
    match_shots,
    parse_job,
    resolve_path,
)


def run(payload: dict) -> dict:
    job = parse_job(payload)
    clips_value = payload.get("clips_dir")
    if not clips_value or not isinstance(clips_value, str):
        from ugc_contract import ContractError
        raise ContractError("clips_dir is required")
    clips_dir = resolve_path(clips_value)
    files, ignored = list_media(clips_dir)
    matches, unmatched, warnings = match_shots(job["shots"], files)
    for name in ignored:
        warnings.append(f"ignored non-media file: {name}")
    warnings.sort()
    return {
        "contract": CONTRACT,
        "step": "ingest",
        "ok": True,
        "orientation_ok": None,
        "deliverable_ready": False,
        "banner": None,
        "job": job,
        "clips_dir": str(clips_dir),
        "out_dir": payload.get("out_dir"),
        "roughcut": bool(payload.get("roughcut")),
        "matches": matches,
        "unmatched_files": unmatched,
        "warnings": warnings,
        "errors": [],
        "flags": [],
    }


def main(argv: list[str] | None = None) -> int:
    return cli_main("ingest", run, argv)


if __name__ == "__main__":
    sys.exit(main())
