#!/usr/bin/env python3
"""
Step 4 — optional internal rough cut: hooks in brief order, then body.

Preview only (720x1280 or 1280x720, ultrafast). Stills hold for 2 seconds.
Wrong-orientation clips are included so review can see the mistake; the
banner still says DO NOT DELIVER. Original audio is kept when the clip has it.

  python3 scripts/ugc_roughcut.py --in organize.json --out roughcut.json
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from ugc_contract import (  # noqa: E402
    CANVAS,
    CONTRACT,
    STILL_HOLD_S,
    cli_main,
    probe_media,
)
from ugc_organize import run as organize_run  # noqa: E402
from ve_ffmpeg import concat_lossless, run as ffmpeg_run  # noqa: E402


def _source_for(match: dict) -> str | None:
    return match.get("deliverable") or match.get("file")


def _encode_segment(src: str, dest: str, width: int, height: int, duration: float, still: bool, has_audio: bool) -> None:
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black,"
        "setsar=1,fps=30,format=yuv420p"
    )
    dur = f"{duration:.3f}"
    if still or not has_audio:
        cmd = ["ffmpeg", "-y", "-v", "error"]
        if still:
            cmd += ["-loop", "1", "-t", dur]
        cmd += ["-i", src, "-f", "lavfi", "-t", dur, "-i",
                "anullsrc=channel_layout=stereo:sample_rate=48000",
                "-vf", vf, "-map", "0:v:0", "-map", "1:a:0", "-t", dur]
    else:
        cmd = [
            "ffmpeg", "-y", "-v", "error", "-i", src,
            "-vf", vf,
            "-af", f"aformat=sample_fmts=fltp:channel_layouts=stereo,aresample=48000,apad=whole_dur={dur}",
            "-t", dur,
        ]
    cmd += [
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "32",
        "-pix_fmt", "yuv420p", "-r", "30",
        "-c:a", "aac", "-b:a", "96k", "-ac", "2", "-ar", "48000",
        "-movflags", "+faststart", dest,
    ]
    ffmpeg_run(cmd)


def _sequence(matches: list[dict]) -> list[dict]:
    present = [row for row in matches if row.get("status") == "matched" and _source_for(row)]
    hooks = [row for row in present if row.get("role") == "hook"]
    body = [row for row in present if row.get("role") != "hook"]
    return hooks + body


def run(payload: dict) -> dict:
    source = payload
    if not source.get("brief_dir"):
        source = organize_run(payload)
    if source.get("errors"):
        failed = dict(source)
        failed["step"] = "roughcut"
        return failed

    job = source["job"]
    width, height = CANVAS[job["orientation"]]
    sequence = _sequence(source.get("matches") or [])
    brief_dir = Path(source["brief_dir"])
    output = brief_dir / "roughcut.mp4"
    segments_meta = []

    if not sequence:
        failed = dict(source)
        failed["step"] = "roughcut"
        failed["ok"] = False
        failed["errors"] = list(source.get("errors") or []) + ["no matched clips to assemble"]
        failed["roughcut"] = None
        return failed

    with tempfile.TemporaryDirectory(prefix="ugc-roughcut-") as temp:
        segment_paths: list[str] = []
        for index, row in enumerate(sequence):
            src = _source_for(row)
            still = row.get("kind") == "still" or Path(src).suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
            probe = row.get("probe") or probe_media(src)
            duration = STILL_HOLD_S if still else max(float(probe.get("duration") or 0), 0.1)
            dest = str(Path(temp) / f"seg_{index:02d}.mp4")
            _encode_segment(
                src, dest, width, height, duration, still, bool(probe.get("has_audio")) and not still
            )
            segment_paths.append(dest)
            segments_meta.append({
                "shot": row["shot"],
                "role": row["role"],
                "kind": row["kind"],
                "source": src,
                "duration": round(duration, 3),
                "orientation_ok": row.get("orientation_ok"),
            })
        concat_lossless(segment_paths, str(output))

    probed = probe_media(str(output))
    errors = list(source.get("errors") or [])
    if probed["width"] != width or probed["height"] != height:
        errors.append(
            f"roughcut canvas is {probed['width']}x{probed['height']}, expected {width}x{height}"
        )
    roughcut = {
        "path": str(output),
        "canvas": {"width": width, "height": height, "orientation": job["orientation"]},
        "segments": segments_meta,
        "duration": probed["duration"],
        "audio": "source audio when present; silence on stills and clips with no audio track",
    }
    orientation_ok = bool(source.get("orientation_ok"))
    return {
        "contract": CONTRACT,
        "step": "roughcut",
        "ok": orientation_ok and not errors,
        "orientation_ok": orientation_ok,
        "deliverable_ready": bool(source.get("deliverable_ready")) and not errors,
        "banner": source.get("banner"),
        "job": job,
        "clips_dir": source.get("clips_dir"),
        "out_dir": source.get("out_dir"),
        "brief_dir": str(brief_dir),
        "checklist_path": source.get("checklist_path"),
        "checklist": source.get("checklist"),
        "matches": source.get("matches") or [],
        "unmatched_files": source.get("unmatched_files") or [],
        "warnings": list(source.get("warnings") or []),
        "errors": errors,
        "flags": list(source.get("flags") or []),
        "roughcut": roughcut,
    }


def main(argv: list[str] | None = None) -> int:
    return cli_main("roughcut", run, argv)


if __name__ == "__main__":
    sys.exit(main())
