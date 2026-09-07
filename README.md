# Mystery Shorts Bot

**An autonomous, multi-agent content pipeline that researches, writes, voices, illustrates, edits, and publishes "Historical Mysteries" YouTube Shorts / TikTok videos — end to end, with no human in the loop until final review.**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/)
[![YouTube](https://img.shields.io/badge/YouTube-@UnsealedLogs-red?logo=youtube)](https://www.youtube.com/channel/UCjVhyRSGpQWqnPZ7sxJJVog)

---

**🎬 This isn't a demo — it's live.** [Unsealed Logs](https://www.youtube.com/channel/UCjVhyRSGpQWqnPZ7sxJJVog) is the YouTube channel of videos produced end to end by this exact pipeline.

## What this is

A single LLM orchestrator (this repo is designed to run under [Claude Code](https://claude.com/claude-code), driven by [`CLAUDE.md`](CLAUDE.md)) plans and executes a 7-stage content pipeline, delegating each stage to a specialized **agent** — a scoped, single-responsibility prompt with its own rules, inputs, and output contract. Every stage writes a physical artifact to disk before the next one is allowed to start, and a dedicated QA gate can reject and re-run any stage that produces bad output.

The result, on a good run: a fully-edited 40-55 second vertical video — karaoke-style word-highlighted subtitles, Ken Burns camera motion, procedurally synthesized sound effects, background music, cinematic color grading — uploaded to YouTube as an unlisted/private Short, ready for human review before going public.

This project exists as a portfolio piece demonstrating **practical multi-agent orchestration**: how to decompose a creative, multi-modal production pipeline (text → speech → images → video → publishing) into agents with clean interfaces, verifiable outputs, and a human-in-the-loop safety gate at the point that matters (publishing).

## Pipeline architecture

```mermaid
flowchart TD
    O["Orchestrator (CLAUDE.md)"] --> A0
    A0["00a · Performance Refresh<br/>pulls real retention → data/hook_insights.md"] --> A0b
    A0b["00b · Topic Research (if pool < 3)<br/>WebSearch demand signals → data/topic_candidates.md"] --> A1
    A1["01 · Content Agent<br/>writes the 5-scene script"] --> A7
    A7["07 · NLP Optimizer<br/>sharpens the hook & pacing"] --> A2
    A2["02 · Asset Agent<br/>TTS voiceover + real archive photos, AI for the rest"] --> A5
    A5{"05 · QA Agent<br/>duration & format checks"}
    A5 -- fail --> A2
    A5 -- pass --> A3
    A3["03 · Editor Agent<br/>Whisper subtitles, SFX, BGM, render"] --> A6
    A6["06 · Cross-Platform Agent<br/>YouTube + TikTok metadata"] --> A4
    A4["04 · Publisher Agent<br/>uploads as Private"]
    A4 --> H["👤 Human review → make Public"]
    H -. "views & retention" .-> A0
```

| # | Agent | Input → Output | Script |
|---|-------|-----------------|--------|
| 0a | Performance Refresh | published channel → `data/hook_insights.md` | `fetch_analytics.py` |
| 0b | [Research Agent](agents/00_research_agent.md) (conditional) | web search → `data/topic_candidates.md` | — (LLM-authored, WebSearch) |
| 1 | [Content Agent](agents/01_content_agent.md) | insights + candidate pool → `scripts/current_data.json` (5-scene script) | — (LLM-authored) |
| 2 | [NLP Optimizer](agents/07_nlp_optimizer_agent.md) | raw script → sharpened hook + tightened pacing | — (LLM-authored) |
| 3 | [Asset Agent](agents/02_asset_agent.md) | script → narration audio + scene images | `generate_audio.py`, `fetch_real_media.py`, `generate_images.py`, `generate_images_fallback.py` |
| 4 | [QA Agent](agents/05_qa_agent.md) | assets → pass/fail report | `qa_check.py` |
| 5 | [Editor Agent](agents/03_editor_agent.md) | assets → final `.mp4` | `build_video.py`, `verify_mp4.py` |
| 6 | [Cross-Platform Agent](agents/06_cross_platform_agent.md) | script + video → `scripts/platform_metadata.json` | — (LLM-authored) |
| 7 | [Publisher Agent](agents/04_publisher_agent.md) | video + metadata → uploaded Short | `upload_video.py` |

## The feedback loop

For its first 30-odd videos this pipeline was open-loop: the Content Agent's only
topic constraint was "don't repeat yourself", and nothing ever told it which of
its hooks had actually worked. Stages 0a and 0b close that loop.

[`scripts/fetch_analytics.py`](scripts/fetch_analytics.py) pulls every published
Short from the YouTube Analytics API, fetches each one's **audience-retention
curve**, and joins it back to the script that produced it by matching the
uploaded title against `assets_archive/*/platform_metadata.json`. The result is
one row per video pairing a measurement with its cause:

```
retention at 3s: 0.86   hook: "Divers pulled it from a shipwreck two thousand
                               years old. A machine with thirty gears."
```

Two files come out of it:

- `data/performance.jsonl` — the full record per video: views, average view
  percentage, shares, subscribers gained, the 101-point retention curve, plus the
  hook text, scene tags and word counts from the archived script.
- `data/hook_insights.md` — a short digest ranking this channel's own hooks by
  3-second retention, which [`01_content_agent`](agents/01_content_agent.md)
  reads before writing scene 1.

Stage 0a is **advisory, not a gate**: if the API is unreachable or the token lacks
scopes, the orchestrator logs it and the run continues on the last digest.

The other half of "open-loop" was topic selection itself: for 30-odd videos the
only filter was "don't repeat a past topic" — a duplicate check, not a demand
signal. Stage 0b closes that gap. [`agents/00_research_agent.md`](agents/00_research_agent.md)
searches Reddit threads, listicles, and uncracked-cipher/artifact roundups for
mystery topics this channel hasn't covered, and writes a ranked shortlist —
topic, demand signal, hook angle — to `data/topic_candidates.md`. It only runs
when the pool drops below 3 unused entries, not every day, so it doesn't burn
search calls re-researching a shortlist that's still fresh. The Content Agent
reads the top entry and writes the script — but doesn't cross it off yet. A
script can still fail QA, a render, or an upload, so the entry only moves to
`## Used` after the video actually uploads, at the same point
`project_made_videos.md` gets its new line. A topic that never shipped stays
available for the next run instead of being burned for nothing.

## Real footage, not just AI impressions

These are documented mysteries, so a lot of them were photographed: the actual
Antikythera mechanism sits in a museum, the Zodiac's Z340 cipher is a scan, the
USS Cyclops was shot at anchor in 1911. An AI impression of any of those loses
to the real thing — viewers can tell, and "this is genuinely the artifact"
is itself a reason to keep watching.

[`scripts/fetch_real_media.py`](scripts/fetch_real_media.py) runs before image
generation. For each scene the Content Agent tagged with a `real_media_query`,
it searches Wikimedia Commons, takes the best match, and normalises it to
1080x1920 — writing to the same `assets/image_{id}.png` path AI generation uses,
so nothing downstream needs a special case. Image generation then skips any file
that already exists, so a real photograph is never silently overwritten.

Two details that matter:

- **License filtering is strict.** Only public domain, CC0, CC BY and CC BY-SA
  are accepted. NonCommercial is rejected (the channel is monetisable) and
  NoDerivatives is rejected (every frame is cropped, graded and panned across).
  Anything with unreadable license metadata is rejected rather than guessed at.
  Attribution for CC BY / CC BY-SA lands in `assets/media_credits.json` and the
  Cross-Platform Agent is required to put it in the description.
- **Landscape sources don't get decapitated.** Most archive photography is 4:3
  or wider, and a centre-crop to 9:16 would cut the subject in half. Instead the
  frame is trimmed at most 20% on the sides, then seated on a heavily darkened,
  blurred blow-up of itself with the edges graded down — the whole artifact stays
  readable and the fill reads as a deliberate matte rather than dead space.

Scenes no camera could have covered — the moment of a disappearance, a
dramatised interior, anything pre-photography — keep using AI generation. That
split is the point: real where real exists, generated where it doesn't.

## The "quality engine" inside the Editor Agent

The bulk of the interesting engineering lives in [`scripts/build_video.py`](scripts/build_video.py):

- **Karaoke subtitles** — `openai-whisper` extracts word-level timestamps from each narration clip; consecutive words are grouped into 2-3 word chunks, rendered in white, with the currently-spoken word highlighted yellow.
- **Phrase-level narration emphasis** — `edge-tts`'s public API flatly rejects real SSML (it XML-escapes whatever text you give it, so `<break/>`/`<emphasis>` tags just get read aloud as text). [`scripts/generate_audio.py`](scripts/generate_audio.py) gets phrase-level dynamics anyway: the NLP Optimizer may wrap one key phrase per script in `**asterisks**`, and the script splits the narration into separate synthesis calls — the marked phrase gets a slower rate, a deeper pitch, and a short breath-pause before it — then stitches the pieces back into one file. Unmarked narration takes the original single-call path, byte-for-byte unchanged.
- **Ken Burns motion** — every still image is rendered 18% oversized and cropped through an eased (`smoothstep`) pan/zoom/shake window, so nothing ever looks like a static slide, and pans never stretch the source image.
- **Procedural SFX synthesis** — 14 effects (thunder, heartbeat, wind, glitch, drone, bell, footsteps, creaky door, whoosh, rain, static, ocean waves, clock tick, distant murmur) are all synthesized from scratch with NumPy (band-passed noise, detuned sine layers, envelope shaping) — no sample library required. A scene can layer up to two tags at once (e.g. wind + heartbeat) for a richer bed without doubling the volume.
- **Cinematic color grading** — an automatic S-curve contrast + desaturation + cooled-shadow grade is applied to every scene, with an optional stronger teal cast for `[COLD]`-tagged scenes.
- **Atmospheric filters** — vignette, film grain, and cold-grade are composited per-scene based on tags chosen by the Content Agent.
- **Broadcast loudness mastering** — the finished mix lands near -19 LUFS on its own, but short-form feeds normalise to about -14 LUFS and only ever turn *loud* uploads down. A two-pass EBU R128 pass masters every render to -14 LUFS / -1 dBTP (video stream-copied, so image quality is untouched) — otherwise the video plays back noticeably quieter than everything around it in the feed.

All of this is driven entirely by tags (`sfx_tag`, `camera_motion`, `visual_filter`, `tts_rate`) that the Content Agent chooses per-scene when it writes the script — the editor is a deterministic renderer, the creative decisions happen upstream in the LLM stage.

## Tech stack

| Concern | Tool |
|---|---|
| Orchestration | Claude Code (`CLAUDE.md` + `agents/*.md`) |
| Text-to-speech | [edge-tts](https://github.com/rany2/edge-tts) (`en-US-ChristopherNeural`) |
| Image generation | Hugging Face Inference API (`FLUX.1-schnell`), with a [pollinations.ai](https://pollinations.ai) fallback |
| Transcription / word timing | [openai-whisper](https://github.com/openai/whisper) |
| Video composition | [MoviePy](https://github.com/Zulko/moviepy) + NumPy + Pillow |
| Publishing | YouTube Data API v3 (`google-api-python-client`, OAuth 2.0) |

## Getting started

### Prerequisites
- Python 3.11+
- `ffmpeg` available on your `PATH` (or set `FFMPEG_BIN_DIR` in `.env`)
- A [Hugging Face](https://huggingface.co/settings/tokens) access token
- A Google Cloud project with the **YouTube Data API v3** and **YouTube Analytics API** enabled,
  and an OAuth 2.0 **Desktop app** client (`client_secrets.json`)

### Install

```bash
git clone https://github.com/hasanemreusta/mystery-shorts-bot.git
cd mystery-shorts-bot
pip install -r requirements.txt
cp .env.example .env   # then fill in HF_TOKEN
```

Place your downloaded OAuth client file at `scripts/client_secrets.json` (git-ignored, never commit this).

### Run a stage manually

Each stage is a standalone script that reads/writes `scripts/current_data.json`. See [`examples/current_data.example.json`](examples/current_data.example.json) for the schema the Content Agent produces.

```bash
python scripts/generate_audio.py      # narration -> assets/audio_*.mp3
python scripts/generate_images.py     # scene art -> assets/image_*.png
python scripts/qa_check.py            # pass/fail report
python scripts/build_video.py         # -> output/final_short.mp4
python scripts/verify_mp4.py output/final_short.mp4
python scripts/upload_video.py        # uploads as Private
```

### Run the full pipeline

The intended usage is to hand [`CLAUDE.md`](CLAUDE.md) to Claude Code as project instructions and let the orchestrator drive all 7 agents end to end — it will pick an unused topic, write the script, generate media, gate on QA, edit, and upload, writing every intermediate artifact to disk along the way.

## Project structure

```
.
├── CLAUDE.md                    # orchestrator instructions (auto-loaded by Claude Code)
├── agents/                      # one scoped prompt per pipeline stage
├── examples/                    # sample current_data.json / platform_metadata.json
├── scripts/                     # the deterministic Python side of each agent
│   ├── generate_audio.py
│   ├── generate_images.py
│   ├── generate_images_fallback.py
│   ├── qa_check.py
│   ├── build_video.py
│   ├── verify_mp4.py
│   └── upload_video.py
├── requirements.txt
└── .env.example
```

Generated at runtime and never committed: `assets/`, `output/`, `assets_archive/`, `scripts/current_data.json`, `scripts/platform_metadata.json` (see [`.gitignore`](.gitignore)).

## Design notes

**Why agents instead of one big prompt.** Each stage in `agents/*.md` is narrow and single-responsibility: it knows its inputs, its output contract, and nothing else. A failure (an image API returning 402, a render producing a truncated `.mp4`) is attributable to exactly one stage. Stages are independently improvable — the Editor Agent's rendering logic has gone through several iterations without touching how scripts are written, because the interface between stages is a stable JSON file (`scripts/current_data.json`), not shared in-process state. And it creates a natural place for a quality gate: the QA Agent sits between asset generation and the (slow, expensive) video render specifically so a bad TTS clip or malformed image never wastes a 10+ minute render.

**Failure philosophy: never destroy a good state.** Two rules the orchestrator enforces on every run: (1) never overwrite a ready-but-unpublished render — if `output/final_short.mp4` already passed QA but couldn't be uploaded (e.g. an expired OAuth token), the next run must not regenerate new content over it; and (2) never upload an unverified file — `verify_mp4.py` runs a real ffmpeg decode pass before every upload, so a file with a missing `moov atom` (the signature of a render interrupted mid-write) fails loudly here instead of silently reaching YouTube as a broken video.

**Per-scene retries, not per-run retries.** Image generation is the flakiest step (rate limits, transient errors from the inference API). Rather than retrying the whole pipeline, `generate_images.py` retries each scene independently before falling back to a keyless provider (`generate_images_fallback.py`) for just the scenes that failed — so one flaky scene never wastes the four that already succeeded.

**Topic memory lives outside the repo.** The orchestrator is expected to consult a persistent record of previously-produced topics before picking a new one, so the channel never repeats a story. That record is intentionally kept outside version control — it's operational state about *this specific channel's* publishing history, not source code. Anyone forking this repo for their own channel starts with no history and should wire up their own equivalent (a database, a flat file, a memory tool — the pipeline doesn't care how it's stored, only that a check happens before Stage 1).

## Known limitations & lessons learned

- **OAuth in "Testing" mode expires fast.** Until the Google Cloud OAuth consent screen is promoted to "Production," refresh tokens issued to this app's client expire every few days, even with `access_type=offline`. `InstalledAppFlow.run_local_server()` — the standard desktop OAuth flow — requires an interactive browser, so a headless/scheduled run has no way to recover from this on its own. The pipeline's response is intentionally conservative: detect the `invalid_grant` failure, stop before touching any files, and report that a human needs to re-authorize — it never retries blindly, regenerates content "to make progress," or archives anything until a real upload has succeeded.
- **The publish step is intentionally never fully autonomous.** Every upload is forced to `privacyStatus: private` — a human always reviews before a video goes public. `upload_video.py` also only requests the narrow `youtube.upload` OAuth scope, not full account access.

## Roadmap

- Move scheduled runs off a local machine onto a small always-on server or CI runner — blocked on solving the OAuth-in-a-headless-environment problem above (likely: promote the app to Production, mint a long-lived refresh token once interactively, store it as an encrypted secret).
- Containerize the pipeline (Dockerfile) once the above is settled.

## License

MIT — see [`LICENSE`](LICENSE).
