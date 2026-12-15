#!/usr/bin/env python3
"""
Shared JSON contract for the ARIA UGC delivery pipeline.

ugcmp_aria (and any orchestration agent) calls the step scripts with one JSON
object in and one JSON object out. Same shape on stdin/stdout, on --in/--out
files, and on POST /api/ugc/*. Deterministic: no clocks, no model calls.

Contract id: aria.ugc.v1
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

CONTRACT = "aria.ugc.v1"

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
STILL_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
MEDIA_EXTS = VIDEO_EXTS | STILL_EXTS

KIND_FOLDER = {
    "talking_head": "talking-head",
    "broll": "b-roll",
    "still": "stills",
}

# Preview canvas. Master delivery is the original file; this is only the rough cut.
CANVAS = {
    "9:16": (720, 1280),
    "16:9": (1280, 720),
}
STILL_HOLD_S = 2.0

STRONG_BROLL = {"broll", "unbox", "pour", "lid", "cutaway", "hands", "closeup"}
WEAK_BROLL = {"product", "demo"}
STOPWORDS = {
    "shot", "clip", "clips", "the", "a", "an", "and", "of", "for", "with",
    "to", "final", "raw", "unedited",
}

VERSION_RE = re.compile(r"\b(?:ver|version|take|tk|v)[\s._-]*(\d+)\b", re.I)
LEADING_NUM_RE = re.compile(r"^(\d{1,3})([a-z])?\b")
ANY_NUM_RE = re.compile(r"\b(\d{1,3})([a-z])?\b")

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_MISMATCH = 2
EXIT_INCOMPLETE = 3


class ContractError(Exception):
    """Input JSON does not satisfy aria.ugc.v1."""


def read_payload(path: str | None) -> dict:
    if path is None or path == "-":
        raw = sys.stdin.read()
    else:
        file_path = Path(path)
        if not file_path.is_file():
            raise ContractError(f"input file not found: {path}")
        raw = file_path.read_text(encoding="utf-8")
    if not raw.strip():
        raise ContractError("empty JSON input")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ContractError(f"invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ContractError("JSON input must be an object")
    version = data.get("contract")
    if version is not None and version != CONTRACT:
        raise ContractError(f"unsupported contract {version!r}; expected {CONTRACT}")
    return data


def write_payload(payload: dict, path: str | None) -> None:
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    if path is None or path == "-":
        sys.stdout.write(text)
        return
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")


def error_result(step: str, message: str, job: dict | None = None) -> dict:
    return {
        "contract": CONTRACT,
        "step": step,
        "ok": False,
        "orientation_ok": None,
        "deliverable_ready": False,
        "banner": None,
        "job": job,
        "matches": [],
        "unmatched_files": [],
        "warnings": [],
        "errors": [message],
        "flags": [],
    }


def exit_code(result: dict) -> int:
    """0 ready, 1 contract/tool error, 2 orientation mismatch, 3 shots missing or unconfirmed."""
    if result.get("errors"):
        return EXIT_ERROR
    step = result.get("step")
    if result.get("orientation_ok") is False and step in {
        "orient", "organize", "roughcut", "pipeline",
    }:
        return EXIT_MISMATCH
    if step == "pipeline" and result.get("deliverable_ready") is False:
        return EXIT_INCOMPLETE
    return EXIT_OK


def http_status(result: dict) -> int:
    code = exit_code(result)
    if code == EXIT_ERROR:
        return 400
    if code == EXIT_MISMATCH:
        return 409
    if code == EXIT_INCOMPLETE:
        return 422
    return 200


def resolve_path(value: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = Path.cwd() / path
    return path.resolve()


def parse_job(payload: dict) -> dict:
    job = payload.get("job")
    if not isinstance(job, dict):
        raise ContractError("job object is required")
    brand = str(job.get("brand") or "").strip()
    brief_id = str(job.get("brief_id") or "").strip()
    orientation = str(job.get("orientation") or "").strip()
    if not brand or not brief_id:
        raise ContractError("job.brand and job.brief_id are required")
    if orientation not in ("9:16", "16:9"):
        raise ContractError("job.orientation must be '9:16' or '16:9'")
    if "/" in brief_id or "\\" in brief_id or brief_id in {".", ".."}:
        raise ContractError("job.brief_id cannot contain a path separator")
    shots_in = job.get("shots")
    if not isinstance(shots_in, list) or not shots_in:
        raise ContractError("job.shots must be a non-empty list")
    shots = [_normalize_shot(item, index) for index, item in enumerate(shots_in)]
    return {
        "brand": brand,
        "brief_id": brief_id,
        "orientation": orientation,
        "shots": shots,
    }


def _normalize_shot(item, index: int) -> dict:
    if isinstance(item, str):
        name, role, kind = item.strip(), None, None
    elif isinstance(item, dict) and str(item.get("name") or "").strip():
        name = str(item["name"]).strip()
        role = item.get("role")
        kind = item.get("kind")
    else:
        raise ContractError(
            "each shot must be a string or an object with name, optional role, optional kind"
        )
    if role not in (None, "hook", "body"):
        raise ContractError(f"shot {name!r} role must be 'hook' or 'body'")
    if kind not in (None, "talking_head", "broll", "still"):
        raise ContractError(f"shot {name!r} kind must be 'talking_head', 'broll', or 'still'")
    if not name:
        raise ContractError("shot name is empty")
    return {"name": name, "role": role, "kind": kind, "index": index}


def tokenize(name: str) -> str:
    stem = Path(name).stem if Path(name).suffix.lower() in MEDIA_EXTS else name
    text = stem.lower().replace("#", " ")
    text = re.sub(r"[_\-.]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def parse_label(name: str) -> dict:
    """Pull shot number, letter version (1A), take (v2), and phrase out of a brief name or filename.

    Brief convention: 'Shot number + short phrase + version', e.g. '1A Hook v2', '#2 Open lid'.
    """
    text = tokenize(name)
    version = None
    version_match = VERSION_RE.search(text)
    if version_match:
        version = int(version_match.group(1))
        text = (text[:version_match.start()] + " " + text[version_match.end():])
        text = re.sub(r"\s+", " ", text).strip()
    number_match = LEADING_NUM_RE.match(text) or ANY_NUM_RE.search(text)
    letter = None
    number = None
    if number_match:
        number = int(number_match.group(1))
        letter = number_match.group(2)
        rest = (text[:number_match.start()] + " " + text[number_match.end():])
        rest = re.sub(r"\s+", " ", rest).strip()
    else:
        rest = text
    phrase = [tok for tok in re.findall(r"[a-z]{2,}", rest) if tok not in STOPWORDS]
    return {
        "number": number,
        "letter": letter,
        "version": version,
        "phrase": phrase,
        "normalized": tokenize(name),
    }


def shot_code(parsed: dict) -> str | None:
    if parsed["number"] is None:
        return None
    code = str(parsed["number"])
    if parsed["letter"]:
        code += parsed["letter"].upper()
    return code


def list_media(clips_dir: Path) -> tuple[list[Path], list[str]]:
    if not clips_dir.is_dir():
        raise ContractError(f"clips_dir is not a directory: {clips_dir}")
    media: list[Path] = []
    ignored: list[str] = []
    for path in sorted(clips_dir.iterdir(), key=lambda item: item.name.casefold()):
        if not path.is_file() or path.name.startswith("."):
            continue
        if path.suffix.lower() in MEDIA_EXTS:
            media.append(path)
        else:
            ignored.append(path.name)
    return media, ignored


def _score(shot: dict, file_label: dict) -> int | None:
    """Higher is better. None means the file cannot be this shot."""
    if shot["number"] is not None and file_label["number"] is not None:
        if shot["number"] != file_label["number"]:
            return None
        # 2B is a different shot from #2. An unlettered file can still weakly
        # fill a lettered shot ("1 Hook.mp4" for "Hook 1A") when nothing better exists.
        if file_label["letter"] and file_label["letter"] != shot["letter"]:
            return None
    if (
        shot["version"] is not None
        and file_label["version"] is not None
        and shot["version"] != file_label["version"]
    ):
        return None

    score = 0
    numbered = shot["number"] is not None and file_label["number"] == shot["number"]
    if numbered:
        score += 100
        if shot["letter"] and file_label["letter"] and shot["letter"] == file_label["letter"]:
            score += 30
        elif shot["letter"] or file_label["letter"]:
            score += 5
    if shot["version"] is not None and file_label["version"] == shot["version"]:
        score += 20
    elif file_label["version"]:
        # Same shot, unlabeled brief: prefer the higher take without beating a real id match.
        score += min(file_label["version"], 9)

    shot_tokens = set(shot["phrase"])
    overlap = shot_tokens & set(file_label["phrase"])
    if shot_tokens:
        coverage = len(overlap) / len(shot_tokens)
    else:
        coverage = 1.0 if numbered else 0.0

    if numbered:
        score += 10 * len(overlap)
        return score
    if shot["number"] is not None and file_label["number"] is None:
        if coverage < 0.5 or not overlap:
            return None
        return 40 + 10 * len(overlap)
    if shot["number"] is None and file_label["number"] is not None:
        if coverage < 0.5 or not overlap:
            return None
        return 40 + 10 * len(overlap)
    if overlap:
        return 40 + 10 * len(overlap)
    return None


def _method_and_confidence(shot: dict, file_label: dict, score: int) -> tuple[str, str]:
    numbers_agree = (
        shot["number"] is not None and file_label["number"] == shot["number"]
    )
    if numbers_agree:
        letters_agree = (shot["letter"] or None) == (file_label["letter"] or None)
        if letters_agree and score >= 100:
            return "filename", "high"
        return "filename", "medium"
    return "phrase", "medium"


def infer_kind(declared: str | None, filename: str, parsed_parts: list[dict]) -> str:
    ext = Path(filename).suffix.lower() if filename else ""
    tokens: set[str] = set()
    blob = ""
    for part in parsed_parts:
        tokens.update(part["phrase"])
        blob += " " + part["normalized"]
    if ext in STILL_EXTS or tokens & {"still", "stills", "photo", "photos"}:
        return "still"
    if "broll" in tokens or "b roll" in blob or "b-roll" in blob:
        return "broll"
    if declared == "still":
        return "still"
    if tokens & STRONG_BROLL:
        return "broll"
    if "hook" in tokens and declared is None:
        return "talking_head"
    if declared:
        return declared
    if tokens & WEAK_BROLL:
        return "broll"
    return "talking_head"


def infer_role(declared: str | None, parsed_parts: list[dict]) -> str:
    if declared in ("hook", "body"):
        return declared
    tokens: set[str] = set()
    for part in parsed_parts:
        tokens.update(part["phrase"])
    if "hook" in tokens:
        return "hook"
    return "body"


def match_shots(shots: list[dict], files: list[Path]) -> tuple[list[dict], list[dict], list[str]]:
    """Match brief shots to clip files by filename. Unnumbered leftovers fill remaining shots in order."""
    files = sorted(files, key=lambda path: path.name.casefold())
    file_labels = [parse_label(path.name) for path in files]
    shot_labels = [parse_label(shot["name"]) for shot in shots]
    candidates: list[tuple[int, int, int]] = []
    for shot_index, shot_label in enumerate(shot_labels):
        for file_index, file_label in enumerate(file_labels):
            score = _score(shot_label, file_label)
            if score is not None and score > 0:
                candidates.append((score, shot_index, file_index))
    candidates.sort(key=lambda item: (-item[0], item[1], item[2]))

    assigned: dict[int, tuple[int, str, str]] = {}
    used_files: set[int] = set()
    for _score_value, shot_index, file_index in candidates:
        if shot_index in assigned or file_index in used_files:
            continue
        method, confidence = _method_and_confidence(
            shot_labels[shot_index], file_labels[file_index], _score_value
        )
        assigned[shot_index] = (file_index, method, confidence)
        used_files.add(file_index)

    # Other takes of a shot already matched (same number + letter) are alternates, not extras.
    alternates: dict[int, list[int]] = {index: [] for index in range(len(shots))}
    for shot_index, (file_index, _method, _confidence) in assigned.items():
        shot_label = shot_labels[shot_index]
        if shot_label["number"] is None:
            continue
        for other_index, other in enumerate(file_labels):
            if other_index in used_files:
                continue
            if other["number"] != shot_label["number"]:
                continue
            if (shot_label["letter"] or None) != (other["letter"] or None):
                continue
            if (
                shot_label["version"] is not None
                and other["version"] not in (None, shot_label["version"])
            ):
                continue
            alternates[shot_index].append(other_index)
            used_files.add(other_index)

    # Order fallback only uses files that do not carry a shot number. A numbered
    # clip is never poured into a different shot (that hides a missing shot and
    # can raise a false orientation mismatch). Low confidence, not delivery-ready.
    open_shots = [index for index in range(len(shots)) if index not in assigned]
    open_files = [
        index for index in range(len(files))
        if index not in used_files and file_labels[index]["number"] is None
    ]
    warnings: list[str] = []
    for shot_index, file_index in zip(open_shots, open_files):
        assigned[shot_index] = (file_index, "order", "low")
        used_files.add(file_index)
        warnings.append(
            "order match is not delivery-ready: "
            f"shot {shots[shot_index]['name']!r} <- {files[file_index].name}"
        )

    seen_names: dict[str, int] = {}
    for shot in shots:
        key = shot["name"].casefold()
        seen_names[key] = seen_names.get(key, 0) + 1
    for name, count in seen_names.items():
        if count > 1:
            warnings.append(f"duplicate shot name {name!r} appears {count} times")

    matches: list[dict] = []
    for shot in shots:
        index = shot["index"]
        if index not in assigned:
            matches.append({
                "shot": shot["name"],
                "shot_index": index,
                "shot_id": shot_code(shot_labels[index]),
                "status": "missing",
                "match_method": None,
                "confidence": None,
                "needs_review": False,
                "file": None,
                "filename": None,
                "kind": shot["kind"] or _kind_from_shot_only(shot, shot_labels[index]),
                "role": infer_role(shot["role"], [shot_labels[index]]),
                "alternates": [],
            })
            continue
        file_index, method, confidence = assigned[index]
        path = files[file_index]
        parts = [shot_labels[index], file_labels[file_index]]
        alt_names = [files[alt].name for alt in alternates.get(index, [])]
        for alt_name in alt_names:
            warnings.append(
                f"{shot['name']}: kept {path.name}; alternate not copied: {alt_name}"
            )
        matches.append({
            "shot": shot["name"],
            "shot_index": index,
            "shot_id": shot_code(shot_labels[index]),
            "status": "matched",
            "match_method": method,
            "confidence": confidence,
            "needs_review": method == "order",
            "file": str(path),
            "filename": path.name,
            "kind": infer_kind(shot["kind"], path.name, parts),
            "role": infer_role(shot["role"], parts),
            "alternates": alt_names,
        })

    unmatched = []
    for file_index, path in enumerate(files):
        if file_index not in used_files:
            unmatched.append({
                "file": str(path),
                "filename": path.name,
                "reason": "no shot",
            })
    unmatched.sort(key=lambda item: item["filename"].casefold())
    return matches, unmatched, warnings


def _kind_from_shot_only(shot: dict, label: dict) -> str:
    if shot["kind"]:
        return shot["kind"]
    return infer_kind(None, shot["name"], [label])


def classify_orientation(width: int, height: int) -> str:
    """Map pixel dimensions to the brief axis. Portrait is 9:16, landscape is 16:9.

    Exact 9:16 vs 4:5 is not the check. The failure this catches is a landscape
    brief shot vertically (or the reverse): height vs width.
    """
    if width <= 0 or height <= 0:
        return "unknown"
    if height > width:
        return "9:16"
    if width > height:
        return "16:9"
    return "1:1"


def probe_media(path: str) -> dict:
    """Probe a clip with the same ffprobe fields as ve_ffmpeg.probe, plus orientation."""
    from ve_ffmpeg import probe

    meta = probe(path)
    width = int(meta.get("width") or 0)
    height = int(meta.get("height") or 0)
    duration = float(meta.get("duration") or 0)
    return {
        "width": width,
        "height": height,
        "duration": round(duration, 3),
        "fps": meta.get("fps") or 0,
        "has_audio": bool(meta.get("has_audio")),
        "orientation": classify_orientation(width, height),
    }


def orientation_banner(job: dict, flags: list[dict]) -> str | None:
    if not flags:
        return None
    lines = [
        "!" * 60,
        "ORIENTATION MISMATCH -- DO NOT DELIVER",
        f"Brief {job['brief_id']} ({job['brand']}) requires {job['orientation']}.",
    ]
    for flag in flags:
        lines.append(
            f"  {flag['filename']} is {flag['detected']} "
            f"({flag['width']}x{flag['height']}) -- shot {flag['shot']!r}"
        )
    lines.append("!" * 60)
    return "\n".join(lines)


def apply_orientation(job: dict, matches: list[dict]) -> tuple[list[dict], list[dict], bool]:
    """Probe matched clips and flag any whose axis disagrees with the brief."""
    expected = job["orientation"]
    flags: list[dict] = []
    updated: list[dict] = []
    for match in matches:
        row = dict(match)
        if row.get("status") != "matched" or not row.get("file"):
            row["probe"] = None
            row["orientation_ok"] = None
            row["orientation_flag"] = "SKIPPED"
            updated.append(row)
            continue
        probed = probe_media(row["file"])
        detected = probed["orientation"]
        ok = detected == expected
        row["probe"] = probed
        row["orientation_ok"] = ok
        row["orientation_flag"] = "OK" if ok else "MISMATCH"
        if not ok:
            flags.append({
                "level": "blocker",
                "code": "ORIENTATION_MISMATCH",
                "shot": row["shot"],
                "shot_index": row["shot_index"],
                "filename": row["filename"],
                "expected": expected,
                "detected": detected,
                "width": probed["width"],
                "height": probed["height"],
            })
        updated.append(row)
    flags.sort(key=lambda item: item["shot_index"])
    return updated, flags, not flags


def summary_counts(matches: list[dict], unmatched: list[dict]) -> dict:
    present = [row for row in matches if row.get("status") == "matched"]
    return {
        "shots": len(matches),
        "present": len(present),
        "missing": sum(1 for row in matches if row.get("status") == "missing"),
        "extra": len(unmatched),
        "alternates": sum(len(row.get("alternates") or []) for row in matches),
        "orientation_mismatches": sum(
            1 for row in matches if row.get("orientation_flag") == "MISMATCH"
        ),
        "order_matches": sum(1 for row in matches if row.get("match_method") == "order"),
    }


def deliverable_ready(matches: list[dict], orientation_ok: bool | None) -> bool:
    if orientation_ok is not True:
        return False
    if not matches:
        return False
    for row in matches:
        if row.get("status") != "matched":
            return False
        if row.get("needs_review"):
            return False
        if row.get("orientation_ok") is not True:
            return False
    return True


def slug(name: str) -> str:
    text = name.lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return (text or "shot")[:48]


def deliverable_filename(match: dict) -> str:
    ext = Path(match["filename"]).suffix.lower()
    label = parse_label(match["filename"])
    base = f"{match['shot_index'] + 1:02d}_{slug(match['shot'])}"
    if label["version"]:
        base += f"_v{label['version']}"
    return base + ext


def cli_main(step: str, run, argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=f"ARIA UGC pipeline step: {step}. JSON in, JSON out (aria.ugc.v1)."
    )
    parser.add_argument(
        "--in", dest="infile", default=None,
        help="JSON input path. Omit or pass - to read stdin.",
    )
    parser.add_argument(
        "--out", dest="outfile", default="-",
        help="JSON output path. - writes stdout (default).",
    )
    parser.add_argument(
        "--contract", action="store_true",
        help="Print the JSON contract and exit.",
    )
    args = parser.parse_args(argv)
    if args.contract:
        write_payload(CONTRACT_SPEC, args.outfile)
        return EXIT_OK
    try:
        payload = read_payload(args.infile)
        result = run(payload)
    except ContractError as exc:
        result = error_result(step, str(exc))
    except Exception as exc:  # noqa: BLE001 — surface tool failures as JSON, not a traceback
        result = error_result(step, f"{type(exc).__name__}: {exc}")
    if result.get("banner"):
        print(result["banner"], file=sys.stderr)
    write_payload(result, args.outfile)
    return exit_code(result)


CONTRACT_SPEC = {
    "contract": CONTRACT,
    "description": (
        "Deterministic UGC delivery steps. Pass JSON to each script via --in or stdin. "
        "Stdout is the JSON result and nothing else. Orientation blockers also print a "
        "banner on stderr. ugcmp_aria should key off flags[].code, orientation_ok, "
        "deliverable_ready, and the process exit code."
    ),
    "steps": ["ingest", "orient", "organize", "roughcut", "pipeline"],
    "exit_codes": {
        "0": "step passed (pipeline: deliverable_ready)",
        "1": "contract or tool error; see errors[]",
        "2": "orientation mismatch; files are still organized; DO NOT DELIVER",
        "3": "pipeline only: a shot is missing or matched only by folder order",
    },
    "http": {
        "GET /api/ugc/contract": "this document",
        "POST /api/ugc/ingest": "step ingest",
        "POST /api/ugc/orient": "step orient (runs ingest first when matches is absent)",
        "POST /api/ugc/organize": "step organize",
        "POST /api/ugc/roughcut": "step roughcut",
        "POST /api/ugc/run": "full pipeline",
    },
    "http_status": {"200": "passed", "400": "errors", "409": "orientation mismatch", "422": "incomplete"},
    "job": {
        "brand": "string",
        "brief_id": "string, used as the deliverable folder name",
        "orientation": "9:16 | 16:9",
        "shots": [
            "string shot name, e.g. 'Hook 1A' or '#2 Open lid'",
            {"name": "string", "role": "hook | body | omit", "kind": "talking_head | broll | still | omit"},
        ],
    },
    "request": {
        "contract": CONTRACT,
        "job": "job object",
        "clips_dir": "folder of raw clips (flat, not nested)",
        "out_dir": "required for organize, roughcut, and pipeline",
        "roughcut": "pipeline only; default false. true also builds the preview mp4",
    },
    "matching": {
        "filename": "shot number + optional letter (1A) + phrase tokens. Highest take wins (v2 over v1) unless the shot name names a take.",
        "phrase": "used when the filename has no usable shot number",
        "order": "leftover shots pair with leftover files that have no shot number, in filename sort order. needs_review=true, not delivery-ready. A numbered clip is never used to fill a different shot.",
        "alternates": "other takes of the same shot id are listed and not copied",
    },
    "folders": {
        "talking_head": "talking-head/",
        "broll": "b-roll/",
        "still": "stills/",
        "checklist": "checklist.json",
        "roughcut": "roughcut.mp4",
    },
    "orientation": {
        "rule": "portrait (height > width) is 9:16; landscape (width > height) is 16:9; square is 1:1 and matches neither",
        "flag": "flags[].code = ORIENTATION_MISMATCH, level blocker. Stderr banner starts with ORIENTATION MISMATCH -- DO NOT DELIVER",
    },
}
