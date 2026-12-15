#!/usr/bin/env python3
"""
Step 3 — copy clips into brief deliverable folders and write the checklist.

  {out_dir}/{brief_id}/talking-head/
  {out_dir}/{brief_id}/b-roll/
  {out_dir}/{brief_id}/stills/
  {out_dir}/{brief_id}/checklist.json

Raw clips are copied, not moved. Names follow brief order:
01_hook-1a_v2.mp4. Missing shots stay in the checklist with status "missing".

  python3 scripts/ugc_organize.py --in orient.json --out organize.json
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from ugc_contract import (  # noqa: E402
    CONTRACT,
    KIND_FOLDER,
    cli_main,
    deliverable_filename,
    deliverable_ready,
    resolve_path,
    summary_counts,
)
from ugc_orient import run as orient_run  # noqa: E402


def _needs_orient(payload: dict) -> bool:
    matches = payload.get("matches")
    if not matches:
        return True
    return any(
        row.get("status") == "matched" and "orientation_flag" not in row
        for row in matches
    )


def run(payload: dict) -> dict:
    source = orient_run(payload) if _needs_orient(payload) else payload
    if source.get("errors"):
        failed = dict(source)
        failed["step"] = "organize"
        return failed
    out_value = payload.get("out_dir") or source.get("out_dir")
    if not out_value or not isinstance(out_value, str):
        from ugc_contract import ContractError
        raise ContractError("out_dir is required")
    out_dir = resolve_path(out_value)
    job = source["job"]
    brief_dir = out_dir / job["brief_id"]
    for folder in KIND_FOLDER.values():
        (brief_dir / folder).mkdir(parents=True, exist_ok=True)

    matches = []
    for row in source["matches"]:
        copied = dict(row)
        copied["deliverable"] = None
        copied["folder"] = None
        if row.get("status") == "matched" and row.get("file"):
            folder = KIND_FOLDER[row["kind"]]
            dest = brief_dir / folder / deliverable_filename(row)
            shutil.copy2(row["file"], dest)
            copied["folder"] = folder
            copied["deliverable"] = str(dest)
        matches.append(copied)

    counts = summary_counts(matches, source.get("unmatched_files") or [])
    orientation_ok = bool(source.get("orientation_ok"))
    ready = deliverable_ready(matches, orientation_ok)
    checklist = {
        "contract": CONTRACT,
        "step": "checklist",
        "brief_id": job["brief_id"],
        "brand": job["brand"],
        "orientation": job["orientation"],
        "deliverable_ready": ready,
        "banner": source.get("banner"),
        "summary": counts,
        "shots": [
            {
                "name": row["shot"],
                "shot_index": row["shot_index"],
                "shot_id": row.get("shot_id"),
                "status": row["status"],
                "kind": row["kind"],
                "role": row["role"],
                "folder": row.get("folder"),
                "match_method": row.get("match_method"),
                "confidence": row.get("confidence"),
                "needs_review": bool(row.get("needs_review")),
                "source_filename": row.get("filename"),
                "deliverable": row.get("deliverable"),
                "alternates": row.get("alternates") or [],
                "orientation_ok": row.get("orientation_ok"),
                "orientation_flag": row.get("orientation_flag"),
                "width": (row.get("probe") or {}).get("width") if row.get("probe") else None,
                "height": (row.get("probe") or {}).get("height") if row.get("probe") else None,
            }
            for row in matches
        ],
        "extra_files": list(source.get("unmatched_files") or []),
        "flags": list(source.get("flags") or []),
    }
    checklist_path = brief_dir / "checklist.json"
    checklist_path.write_text(
        json.dumps(checklist, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return {
        "contract": CONTRACT,
        "step": "organize",
        "ok": orientation_ok and not source.get("errors"),
        "orientation_ok": orientation_ok,
        "deliverable_ready": ready,
        "banner": source.get("banner"),
        "job": job,
        "clips_dir": source.get("clips_dir"),
        "out_dir": str(out_dir),
        "brief_dir": str(brief_dir),
        "checklist_path": str(checklist_path),
        "checklist": checklist,
        "matches": matches,
        "unmatched_files": source.get("unmatched_files") or [],
        "warnings": list(source.get("warnings") or []),
        "errors": list(source.get("errors") or []),
        "flags": list(source.get("flags") or []),
    }


def main(argv: list[str] | None = None) -> int:
    return cli_main("organize", run, argv)


if __name__ == "__main__":
    sys.exit(main())
