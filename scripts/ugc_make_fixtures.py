#!/usr/bin/env python3
"""Generate the tiny sample clips used by the UGC orientation tests.

One vertical talking-head take (and a second take), one horizontal B-roll,
one vertical still. Re-run any time; output is deterministic given ffmpeg.

  python3 scripts/ugc_make_fixtures.py
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLIPS = ROOT / "fixtures" / "ugc" / "clips"

# name, size, duration or "still", lavfi color
SPECS = [
    ("1A Hook v1.mp4", "270x480", "0.5", "0x2244aa"),
    ("1A Hook v2.mp4", "270x480", "0.5", "0x3366cc"),
    ("2 Open lid v1.mp4", "480x270", "0.5", "0xcc5522"),
    ("3 Hero still.png", "270x480", "still", "0x88aa22"),
]


def _run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def generate(dest: Path | None = None) -> Path:
    out = dest or CLIPS
    out.mkdir(parents=True, exist_ok=True)
    for name, size, duration, color in SPECS:
        target = out / name
        if duration == "still":
            _run([
                "ffmpeg", "-y", "-v", "error",
                "-f", "lavfi", "-i", f"color=c={color}:s={size}:d=0.1",
                "-frames:v", "1", str(target),
            ])
            continue
        _run([
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", f"color=c={color}:s={size}:d={duration}:r=30",
            "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-shortest",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast", "-crf", "32",
            "-c:a", "aac", "-b:a", "64k", "-ac", "2",
            "-movflags", "+faststart", str(target),
        ])
    return out


def main() -> int:
    path = generate()
    print(f"wrote {len(SPECS)} fixtures in {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
