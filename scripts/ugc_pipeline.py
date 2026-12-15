#!/usr/bin/env python3
"""
Run the UGC delivery slice: ingest -> orient -> organize -> optional rough cut.

  python3 scripts/ugc_pipeline.py --in fixtures/ugc/job.json --out result.json

Set "roughcut": true in the JSON to also build the hooks-then-body preview.
Stdout is the JSON result. A landscape-brief-shot-vertically failure exits 2
and prints the DO NOT DELIVER banner on stderr. The checklist is still written.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from ugc_contract import CONTRACT, cli_main  # noqa: E402
from ugc_organize import run as organize_run  # noqa: E402
from ugc_roughcut import run as roughcut_run  # noqa: E402


def run(payload: dict) -> dict:
    if payload.get("roughcut") is True:
        result = roughcut_run(payload)
    else:
        result = organize_run(payload)
        result["roughcut"] = None
    result["step"] = "pipeline"
    result["steps_run"] = ["ingest", "orient", "organize"] + (
        ["roughcut"] if payload.get("roughcut") is True else []
    )
    # organize/roughcut set ok from orientation only. The pipeline gate is delivery.
    if result.get("errors"):
        result["ok"] = False
        result["deliverable_ready"] = False
    else:
        result["ok"] = bool(result.get("deliverable_ready"))
    result["contract"] = CONTRACT
    return result


def main(argv: list[str] | None = None) -> int:
    return cli_main("pipeline", run, argv)


if __name__ == "__main__":
    sys.exit(main())
