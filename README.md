<div align="center">

# 🎬 AI Video Editor

### Edit your videos by just talking to it. Auto-cut filler, auto-place B-roll, auto-caption, and turn one long video into ready-to-post Shorts.

**The open-source AI video editor for founders, creators, and marketers.**
Feed it a raw talking-head recording → get back a polished, captioned video **plus** vertical Shorts **plus** ready-to-post captions, hooks, and hashtags. No timeline. No menus. You talk, it edits.

[Quick Start](#-quick-start-2-minutes) · [What it does](#-what-it-does) · [Make it yours](#-make-it-edit-like-you-tasteyaml) · [How it works](#-how-it-works) · [UGC pipeline](#ugc-delivery-pipeline) · [FAQ](#-faq)

</div>

---

## Why this exists

Editing video is the #1 bottleneck between a founder and consistent content. Hiring an editor is slow and expensive; learning Premiere is a rabbit hole; the "one-click" apps give you generic slop you can't customize.

**This is different.** It's an AI video editor you run yourself (or inside [FounderOS](https://evrythingai.com)) that does the mechanical 90% of editing — the part that's identical every time — to a consistent, professional standard, and lets *you* keep the taste. You describe what you want in plain English, it shows you the plan, you approve, it renders. Then it hands you Shorts and ready-to-paste captions for every platform.

> **Honest promise:** this reliably produces solid, **B-level automated edits** — clean cuts, captions that pop, B-roll landed on the right word, color graded, loudness-normalized, with Shorts and post copy. It is **A-level consistent**: it nails the repeatable craft every time. The creative taste calls (which B-roll meme, the exact joke timing) stay yours — it shows you options and learns your style. It does not pretend to replace a senior editor's judgment; it replaces the 3 hours of tedium before judgment matters.

---

## ✨ What it does

| | |
|---|---|
| 🎙️ **Transcribes** | Word-level transcript so every cut, caption, and B-roll lands on the exact word. |
| ✂️ **Cuts filler + dead air** | Removes "um, uh, like, you know," false starts, and long pauses — snapped to word boundaries so nothing clips. |
| 🎞️ **Finds + places B-roll** | Classifies each moment (receipt / entity / concept), sources it from sources you trust, and lays it **on the word being spoken**. |
| 🎨 **Color grades** | Auto, subtle, punch, or cinematic — or your own look. |
| 💬 **Burns captions** | Bold, readable captions with **pain words in orange, money words in green** — the style that stops scroll. Auto-fits so text never clips on vertical. |
| 📱 **Finds the viral moments** | Scores every moment by **how it's delivered** — audio energy spikes, laughter, dramatic pauses — not just the words, then an LLM picks the clips that would actually perform (rejecting stumbles and mid-thoughts) and cuts them into Shorts. |
| 📝 **Writes the captions to post** | Per-platform caption + hook + hashtags for TikTok, Reels, YouTube Shorts, X, and LinkedIn. |
| 🌐 **Builds a review page** | A beautiful HTML page: every clip playable, copy-paste captions per platform, posting checklist. Double-click to open. |
| 🤖 **Runs on autopilot** | Drop videos in a folder → edited videos + Shorts + post copy come out. |
| 🎯 **Edits in *your* style** | One `taste.yaml` file. Change a value → every future edit matches you. |

---

## 🚀 Quick Start (2 minutes)

**Requirements:** macOS or Linux, Python 3.10+, [`ffmpeg`](https://ffmpeg.org/download.html). For best transcription, an [ElevenLabs](https://elevenlabs.io) API key (free tier works). For sourcing B-roll from the web, [`yt-dlp`](https://github.com/yt-dlp/yt-dlp).

```bash
# 1. Clone it
git clone https://github.com/EverythingAI-Pro/ai-video-editor.git
cd ai-video-editor

# 2. One-time setup (creates a local Python env with Pillow, numpy, requests)
bash scripts/setup.sh

# 3. Add your transcription key (optional but recommended)
cp .env.example .env        # then paste your ELEVENLABS_API_KEY

# 4. Edit a video — cut, caption, B-roll, Shorts, AND a post-ready review page
.venv/bin/python scripts/edit.py /path/to/your-video.mp4
```

When it finishes you'll have, next to your video in an `edit/` folder:

```
edit/
├── your-video.edited.mp4      ← the polished main edit (cut + captions + color)
├── your-video.short0.mp4      ← vertical Shorts pulled from it
├── review.html                ← OPEN THIS: play everything, copy captions, post
├── your-video.postpack.json   ← captions + hooks + hashtags per platform
└── manifest.json              ← what happened
```

**Open `review.html`** and you've got a clip-by-clip dashboard with copy-paste captions for every platform and a posting checklist. That's the whole loop: raw recording in, content calendar out.

> Using this inside **FounderOS**? You don't touch the terminal at all — just say **"Edit my video"** in chat and attach a clip. See [SKILL.md](SKILL.md).

---

## 🎛️ Make it edit like *you* (`taste.yaml`)

This is the part that makes it *yours*. One commented file controls everything:

```yaml
captions:
  font: "HelveticaNeue-Bold"   # or "Impact", "Menlo", or a path to your .ttf
  case: "upper"                # UPPER (ad style) · sentence · lower
  words_per_line: 3            # 2 = punchy · 4-5 = calm
  position: "lower"            # lower (safe for Shorts UI) · center · upper
  highlight: true              # pain words orange, money words green
cut:
  aggressiveness: "medium"     # gentle · medium · tight
  remove_silences_over_s: 1.2
color:
  grade: "auto"                # auto · subtle · neutral_punch · warm_cinematic · none
broll:
  density: "medium"            # light ~10% · medium ~25% · heavy ~50%
  trusted_sources:             # B-roll search stays INSIDE this list
    - "@anthropic-ai [tech]"
    - "Lenny's Podcast [business]"
shorts:
  count: 3
  min_hook_score: 55           # only clips with strong hooks ship
```

**Change one value, save, re-run — your next edit reflects it.** Make your captions yellow and centered, cut tighter, switch to a cinematic look — it's all one file, no code.

---

## 🧠 How it works

```
your video ─▶ transcribe ─▶ cut filler/silence ─▶ find + place B-roll ─▶ color grade
                                                                              │
   review.html ◀── post pack ◀── make Shorts ◀── burn captions ◀────────────┘
   (open & post)   (per platform)  (hook rubric)   (last, over the b-roll)
```

Each step is a small, readable Python script in [`scripts/`](scripts/) that shells out to `ffmpeg`. Nothing is a black box:

- **`ve_transcribe.py`** — word-level transcript (ElevenLabs Scribe, with caption + provided-JSON fallbacks)
- **`ve_cut.py`** — filler + silence removal → an edit plan you can read
- **`ve_broll.py`** — route classification + trusted-source search + place-on-the-word
- **`ve_captions.py`** — caption rendering (works even where `ffmpeg` lacks libass)
- **`ve_render.py`** — assembles it all in the correct order
- **`ve_shorts.py`** — the 8-pattern viral-hook rubric
- **`ve_postpack.py`** — per-platform captions / hooks / hashtags
- **`ve_publish.py`** — the HTML review page
- **`edit.py`** — runs the whole thing in one command
- **`autopilot.py`** — folder in → edited videos out

See [`references/`](references/) for the editing craft (B-roll routing, caption craft, Shorts rubric) and [`SKILL.md`](SKILL.md) for the conversational flow.

---

## 🤖 Posting (optional)

The recommended way to post is **native upload** from the review page (better reach than API posts) — the page gives you copy-paste captions and a checklist. If you want true hands-off scheduling, [`ve_post.py`](scripts/ve_post.py) can push to **Buffer** or your own **Make/Zapier/n8n webhook** using *your* keys. It's off by default and never posts without `--confirm`.

---

## UGC delivery pipeline

This is the slice `ugcmp_aria` calls when a creator turns in a brief: a brand, a brief id, an orientation (`9:16` or `16:9`), an ordered shot list (`Hook 1A`, `#2 Open lid`, …), and a folder of raw clips. It does not edit. It ingests, checks orientation, lays the clips into delivery folders, and can build a hooks-then-body rough cut for internal review.

Each step is a deterministic script. JSON in, JSON out, no model calls. Same object on stdin/stdout, on `--in`/`--out`, and on `POST /api/ugc/*`. Contract id: **`aria.ugc.v1`**. Machine-readable copy: `GET /api/ugc/contract` or `python3 scripts/ugc_pipeline.py --contract`.

| Step | Script | What it does |
|---|---|---|
| 1 | `scripts/ugc_ingest.py` | Match each clip to a shot by filename, then by folder order for leftovers. |
| 2 | `scripts/ugc_orient.py` | ffprobe every match. Portrait is `9:16`, landscape is `16:9`, square is `1:1` and matches neither. |
| 3 | `scripts/ugc_organize.py` | Copy into `talking-head/`, `b-roll/`, `stills/`. Write `checklist.json` (present / missing). |
| 4 | `scripts/ugc_roughcut.py` | Optional. Hooks in brief order, then body, scaled to a preview canvas. |
| all | `scripts/ugc_pipeline.py` | Runs 1–3, plus 4 when `"roughcut": true`. |

Filename convention the matcher expects: **shot number + short phrase + version**. `1A Hook v2.mp4` matches shot `Hook 1A` (highest take wins; `v1` is listed as an alternate and not copied). `#2 Open lid` matches `2 Open lid v1.mp4`. A numbered clip is never used to fill a different shot. Files with no shot number fill leftover shots in filename order, at low confidence, and that match is **not** delivery-ready until someone confirms it. Set `role` (`hook`/`body`) and `kind` (`talking_head`/`broll`/`still`) on a shot object when the brief already knows them; otherwise they are inferred from the name (`hook` → talking head, `lid`/`unbox`/`b-roll` → B-roll, image or the word `still` → stills).

Orientation mismatches are a blocker, including a landscape brief shot vertically. The process still writes the checklist, prints a banner on stderr, and exits **2**. Stdout stays pure JSON.

```
!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
ORIENTATION MISMATCH -- DO NOT DELIVER
Brief BRF-220 (Northstar) requires 16:9.
  1A Hook v2.mp4 is 9:16 (270x480) -- shot 'Hook 1A'
!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
```

The check is the axis (height vs width), not an exact 9:16 pixel ratio. A 4:5 portrait counts as `9:16`. Square matches neither brief.

### Run it

From the repo root, against the checked-in fixtures (one vertical take, one horizontal B-roll, one vertical still):

```bash
python3 scripts/ugc_pipeline.py --in fixtures/ugc/job.json --out result.json
```

Regenerate those clips with `python3 scripts/ugc_make_fixtures.py`. Tests:

```bash
python3 -m unittest discover -s tests -p "test_ugc*.py"
```

HTTP (same body, same JSON back). These routes are unauthenticated so an orchestrator on the host can call them; do not put them on the public internet as-is.

| Status | Meaning |
|---|---|
| 200 | Step passed. Pipeline: `deliverable_ready` is true. |
| 400 | Contract or tool error. See `errors[]`. |
| 409 | Orientation mismatch. Body is still the full result. Do not deliver. |
| 422 | Pipeline only: a shot is missing, or matched only by folder order. |

```bash
curl -s -X POST http://localhost:8080/api/ugc/run \
  -H 'content-type: application/json' \
  --data @fixtures/ugc/job.json
```

| Exit | Meaning |
|---|---|
| 0 | Step passed. Pipeline: every shot matched by filename or phrase, orientation ok. |
| 1 | Contract or tool error. |
| 2 | `ORIENTATION_MISMATCH`. Organize still ran. |
| 3 | Pipeline only: missing shot or order-only match, orientation ok. |

Paths in the request may be relative to the process cwd. Paths in the result are absolute.

### Request

```json
{
  "contract": "aria.ugc.v1",
  "job": {
    "brand": "Northstar",
    "brief_id": "BRF-220",
    "orientation": "16:9",
    "shots": [
      "Hook 1A",
      {"name": "#2 Open lid", "role": "body", "kind": "broll"},
      "3 Hero still",
      "4 CTA"
    ]
  },
  "clips_dir": "fixtures/ugc/clips",
  "out_dir": "ugc-deliverables",
  "roughcut": false
}
```

`shots[]` is a string, or `{name, role?, kind?}`. `out_dir` is required for organize, roughcut, and the pipeline. `roughcut: true` adds the preview. Omit `contract` and it still accepts the object; a different contract id is an error.

### Result

Every step returns this envelope. Later steps add fields; they do not drop earlier ones, so the pipeline output is also a valid organize result.

| Field | Meaning |
|---|---|
| `contract` | Always `aria.ugc.v1`. |
| `step` | `ingest`, `orient`, `organize`, `roughcut`, or `pipeline`. |
| `ok` | Step gate. Pipeline `ok` is `deliverable_ready`. |
| `orientation_ok` | `false` when any matched clip's axis disagrees with the brief. |
| `deliverable_ready` | Every shot matched (not by folder order) and `orientation_ok`. |
| `banner` | The stderr text, or `null`. |
| `flags[]` | Blockers. `code` is `ORIENTATION_MISMATCH`, `level` is `blocker`. Key off this. |
| `matches[]` | One row per shot, in brief order. |
| `unmatched_files[]` | Clips that belong to no shot. |
| `warnings[]` | Alternates not copied, order matches, ignored non-media files. |
| `errors[]` | Tool/contract failures. Empty on a mismatch; a mismatch is a flag, not an error. |
| `checklist` | Present on organize and pipeline. Also written to `{out_dir}/{brief_id}/checklist.json`. |
| `roughcut` | Present on the rough-cut step, and on the pipeline when requested. Otherwise `null` on the pipeline. |

`matches[]` rows: `shot`, `shot_index`, `shot_id` (`1A`, `2`, …), `status` (`matched`/`missing`), `match_method` (`filename`/`phrase`/`order`/`null`), `confidence` (`high`/`medium`/`low`), `needs_review` (true for order matches), `file`, `filename`, `kind`, `role`, `alternates`, and after orient: `probe` `{width, height, duration, fps, has_audio, orientation}`, `orientation_ok`, `orientation_flag` (`OK`/`MISMATCH`/`SKIPPED`). After organize: `folder`, `deliverable`.

Delivery tree:

```
ugc-deliverables/BRF-220/
├── talking-head/01_hook-1a_v2.mp4
├── b-roll/02_2-open-lid_v1.mp4
├── stills/03_3-hero-still.png
├── checklist.json
└── roughcut.mp4          # only when roughcut is true
```

Preview canvas is `720x1280` for `9:16` and `1280x720` for `16:9`. Stills hold for 2 seconds. Source audio is kept when the clip has an audio track; stills are silent. A mismatched clip is still in the cut so review can see it, and the banner still says do not deliver.

Chaining: pass a step's JSON straight into the next script. Orient, organize, and roughcut also accept the original request and run the earlier steps themselves.

### Not in this slice

Captions, color, filler cuts, and B-roll placement stay in the existing `scripts/ve_*.py` editor. This pipeline does not upload to a client, does not authenticate the HTTP routes, and does not treat an exact 4:5 vs 9:16 ratio as a mismatch. Kind/role on a string shot name is a keyword guess.

---

## ❓ FAQ

**Is it actually good, or is it AI slop?** It does the mechanical work (cuts, captions, color, B-roll timing, Shorts, post copy) to a consistent professional bar, and keeps you in the loop on taste calls. The output is genuinely postable. It is not a magic "make me Casey Neistat" button — nothing is.

**Do I need to know how to code?** No. Run one command, or use it inside FounderOS by saying "Edit my video." To customize, you edit one plain-English config file.

**Do I need API keys?** Only for best-quality transcription (ElevenLabs, free tier fine) and web B-roll sourcing (`yt-dlp`, free, no key). Everything else — cutting, captioning, color, Shorts, the review page — runs locally with no keys.

**What platforms does it make content for?** Vertical Shorts for TikTok, Instagram Reels, and YouTube Shorts, plus caption packs for those + X and LinkedIn.

**Does it work on Windows?** The engine is `ffmpeg` + Python, which run on Windows, but setup is tuned for macOS/Linux. Windows via WSL works today; native Windows support is on the roadmap.

---

## 🛠️ Built on great open source

- The editing pipeline and production-correctness rules build on the proven [video-use](https://github.com/) methodology.
- B-roll sourcing/placement is adapted from [**b-roll-finder**](https://github.com/louisedesadeleer/b-roll-finder) by Louise de Sadeleer (MIT — carried in [`vendor/b-roll-finder/`](vendor/b-roll-finder/)).
- Captions, color, and concat run on [`ffmpeg`](https://ffmpeg.org/). Transcription via [ElevenLabs Scribe](https://elevenlabs.io). B-roll downloads via [`yt-dlp`](https://github.com/yt-dlp/yt-dlp).

## 📄 License

MIT — see [LICENSE](LICENSE). Use it, fork it, ship it.

---

<div align="center">

**Built by [EveryThingAi](https://evrythingai.com)** — the operating system for founders running an AI company.
If this saved you an afternoon, ⭐ the repo so other founders find it.

`ai video editor` · `auto captions` · `auto b-roll` · `make shorts from long video` · `ffmpeg video automation` · `content repurposing` · `faceless video editing`

</div>
