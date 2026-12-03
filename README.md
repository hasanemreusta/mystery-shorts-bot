# Mystery Shorts Bot

**An autonomous, multi-agent content pipeline that researches, writes, voices, renders (in three.js — no AI-generated images) and publishes "Historical Mysteries" YouTube Shorts, end to end, with no human in the loop until final review.**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/)
[![three.js](https://img.shields.io/badge/render-three.js-black?logo=threedotjs)](https://threejs.org/)
[![YouTube](https://img.shields.io/badge/YouTube-@UnsealedLogs-red?logo=youtube)](https://www.youtube.com/channel/UCjVhyRSGpQWqnPZ7sxJJVog)

---

**🎬 This isn't a demo — it's live.** [Unsealed Logs](https://www.youtube.com/channel/UCjVhyRSGpQWqnPZ7sxJJVog) is the YouTube channel of videos produced end to end by this exact pipeline.

![Five frames from one video: a year counter, a dot-matrix globe, index cards, a case report with a red stamp, and the closing question](docs/shots.jpg)

<sub>Frames from one episode ("The Wanggongchang Explosion"). Nothing here is a generated image: every frame is a three.js scene built from facts the script supplies — a date, coordinates, a document's text, a name on a card.</sub>

## What this is

A single LLM orchestrator (this repo is designed to run under [Claude Code](https://claude.com/claude-code), driven by [`CLAUDE.md`](CLAUDE.md)) plans and executes a 7-stage content pipeline, delegating each stage to a specialized **agent** — a scoped, single-responsibility prompt with its own rules, inputs, and output contract. Every stage writes a physical artifact to disk before the next one is allowed to start, and a dedicated QA gate can reject and re-run any stage that produces bad output.

The result, on a good run: a 40-55 second vertical video — every frame rendered in three.js, word-exact subtitles, procedurally synthesized sound effects, background music, -14 LUFS mastering — uploaded to YouTube as a private Short, ready for human review before going public.

This project exists as a portfolio piece demonstrating **practical multi-agent orchestration**: how to decompose a creative, multi-modal production pipeline (research → script → speech → rendered scenes → publishing) into agents with clean interfaces, verifiable outputs, and a human-in-the-loop safety gate at the point that matters (publishing).

## Pipeline architecture

```mermaid
flowchart TD
    O["Orchestrator (CLAUDE.md)"] --> A0
    A0["00a · Performance Refresh<br/>pulls real retention → data/hook_insights.md"] --> A0b
    A0b["00b · Topic Research (if pool < 3)<br/>WebSearch demand signals → data/topic_candidates.md"] --> A1
    A1["01 · Content Agent<br/>writes the 5-scene script"] --> A7
    A7["07 · NLP Optimizer<br/>sharpens the hook & pacing"] --> A2
    A2["02 · Asset Agent<br/>TTS + word timings, real archive photos, sound mix"] --> A5
    A5{"05 · QA Agent<br/>script, timeline & asset checks"}
    A5 -- fail --> A2
    A5 -- pass --> A3
    A3["03 · Render Director<br/>three.js stills → visual QA → full render"] --> A6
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
| 3 | [Asset Agent](agents/02_asset_agent.md) | script → narration + word timeline, archive photos, final sound mix | `generate_voice.py`, `fetch_real_media.py`, `mix_audio.py` |
| 4 | [QA Agent](agents/05_qa_agent.md) | script + assets → pass/fail report (and a visual pass over the stills) | `qa_check.py` |
| 5 | [Render Director](agents/03_editor_agent.md) | script + assets → final `.mp4` | `renderer/render.mjs`, `verify_mp4.py` |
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

## Real footage, never fake footage

These are documented mysteries, so a lot of them were photographed: the actual
Antikythera mechanism sits in a museum, the Zodiac's Z340 cipher is a scan, the
USS Cyclops was shot at anchor in 1911. A generated impression of any of those
loses to the real thing — viewers can tell, and "this is genuinely the artifact"
is itself a reason to keep watching.

[`scripts/fetch_real_media.py`](scripts/fetch_real_media.py) handles every
scene the Content Agent cast as a `photo` shot: it searches Wikimedia Commons
with the scene's query, takes the best license-cleared match and keeps the
photograph's own framing — the renderer lays it on the desk as a physical
print, so nothing gets cropped to 9:16.

- **License filtering is strict.** Only public domain, CC0, CC BY and CC BY-SA
  are accepted. NonCommercial is rejected (the channel is monetisable) and
  NoDerivatives is rejected. Anything with unreadable license metadata is
  rejected rather than guessed at. Attribution for CC BY / CC BY-SA lands in
  `assets/media_credits.json` and the Cross-Platform Agent is required to put
  it in the description.
- **No AI fallback.** A `photo` shot with no usable photograph is rewritten as
  another shot type. A fake photo of a real case is exactly the slop this
  channel is built to avoid.

## The picture: a three.js renderer instead of generated images

The first ~60 videos used FLUX stills with Ken Burns motion — the same look as
every other faceless channel. v3 replaced that whole stage. The Content Agent no
longer writes image prompts; it **casts each scene as a shot** from a fixed
library and fills in the real facts:

| shot | what's on screen |
|---|---|
| `location` | dot-matrix globe from Natural Earth coastlines, turning to the real lat/lon; pin + typed coordinates |
| `date` | the year in a serif, digits rolling into place like a mechanical counter |
| `document` | a log / letter / telegram / report as real paper on a desk; the key phrase marked in red on its cue word; optional ink stamp |
| `cipher` | the actual glyphs cut into a stone height-map, found by a raking torch, painted red as they're named |
| `photo` | a real archival photograph as a taped print with a typed caption card |
| `count` | N figures under one light that go out one by one, leaving red rings |
| `list` | index cards (suspects, theories, who tried) struck through on cue |
| `timeline` | dated markers along a line the camera travels down |
| `question` | the closing question typeset word-by-word with the voice |

The art direction is fixed and shared: a dark desk, one warm key light, dust
in the beam, aged paper and stone generated procedurally, one accent colour
(evidence red) that is spent only on the thing the viewer must notice, film
grain, vignette, lens fringing, ACES tonemapping. A running `CASE FILE nnn`
label ties the videos into a series.

How it renders ([`renderer/`](renderer/)):

- **Frame-exact, deterministic.** `render.mjs` opens the page in headless
  Edge/Chrome (system browser, GPU via ANGLE) and calls `renderFrame(t)` per
  frame; nothing runs on a wall clock, so a re-render is identical. JPEG frames
  stream straight into ffmpeg with the sound mix.
- **Picture cut to the voice.** [`generate_voice.py`](scripts/generate_voice.py)
  keeps edge-tts's own WordBoundary events from synthesis (no Whisper pass, no
  guessing), so subtitles are word-exact and every animation can fire on a
  spoken word (`highlight_cue: "Nobody"`, `place_cue: "Staffordshire"`).
- **Subtitles with restraint.** Condensed sans, sentence case, up to four
  words, unspoken words dimmed, a thin red underline tracking the voice; the
  `**emphasised**` phrase is the only red text.
- **Stills before the render.** `render.mjs --stills` writes a few frames per
  scene in seconds; the QA Agent looks at them (cut-off text, collisions,
  blown-out frames, wrong facts) before the full render runs. A full render
  takes about two minutes (roughly 13 fps on an integrated Intel GPU).
- **Sound.** 14 procedurally synthesized SFX ([`sound_design.py`](scripts/sound_design.py)),
  a soft air-push on every cut, music ducked under the voice, two-pass EBU R128
  mastering to -14 LUFS ([`mix_audio.py`](scripts/mix_audio.py)).
- **Phrase-level emphasis.** edge-tts escapes real SSML, so one `**phrase**`
  per script is synthesized as its own slower, deeper call with a breath-pause
  before it and stitched back, with its word timings shifted to match.

## Tech stack

| Concern | Tool |
|---|---|
| Orchestration | Claude Code (`CLAUDE.md` + `agents/*.md`) |
| Text-to-speech + word timing | [edge-tts](https://github.com/rany2/edge-tts) (`en-US-ChristopherNeural`, WordBoundary events) |
| Picture | [three.js](https://threejs.org) in headless Edge/Chrome via [playwright-core](https://playwright.dev) |
| Map data | [world-atlas](https://github.com/topojson/world-atlas) (Natural Earth, public domain) |
| Archive photos | Wikimedia Commons API (license-filtered) |
| Sound | NumPy synthesis + ffmpeg loudnorm |
| Encoding | ffmpeg (bundled via `imageio-ffmpeg`), H.264 + AAC |
| Publishing | YouTube Data API v3 (`google-api-python-client`, OAuth 2.0) |

## Getting started

### Prerequisites
- Python 3.11+ and Node.js 18+
- A Chromium-based browser (Edge ships with Windows; set `CHROME_PATH` otherwise)
- A Google Cloud project with the **YouTube Data API v3** and **YouTube Analytics API** enabled,
  and an OAuth 2.0 **Desktop app** client (`client_secrets.json`)

### Install

```bash
git clone https://github.com/hasanemreusta/mystery-shorts-bot.git
cd mystery-shorts-bot
pip install -r requirements.txt
cd renderer && npm install && cd ..
```

Place your downloaded OAuth client file at `scripts/client_secrets.json` (git-ignored, never commit this).

### Run a stage manually

Each stage is a standalone script that reads/writes `scripts/current_data.json`. See [`examples/current_data.example.json`](examples/current_data.example.json) for the schema the Content Agent produces.

```bash
python scripts/qa_check.py --schema   # validate the script + shot list
python scripts/generate_voice.py      # -> assets/voice.wav + timeline.json
python scripts/fetch_real_media.py    # photo shots -> assets/photo_*.jpg
python scripts/mix_audio.py           # -> assets/mix.wav (-14 LUFS)
python scripts/qa_check.py            # assets gate
node renderer/render.mjs --stills     # a few frames per scene -> output/stills/
node renderer/render.mjs              # -> output/final_short.mp4
python scripts/verify_mp4.py output/final_short.mp4
python scripts/upload_video.py        # uploads as Private
```

### Run the full pipeline

The intended usage is to hand [`CLAUDE.md`](CLAUDE.md) to Claude Code as project instructions and let the orchestrator drive all 7 agents end to end — it will pick an unused topic, write the script, voice it, render it, gate on QA, and upload, writing every intermediate artifact to disk along the way.

## Project structure

```
.
├── CLAUDE.md                    # orchestrator instructions (auto-loaded by Claude Code)
├── agents/                      # one scoped prompt per pipeline stage
├── docs/                        # README imagery
├── examples/                    # sample current_data.json / platform_metadata.json
├── renderer/                    # three.js renderer
│   ├── render.mjs               # headless browser -> frames -> ffmpeg
│   └── web/                     # main.js (engine + post), subs.js, lib.js, shots/*.js
├── scripts/                     # the deterministic Python side of each agent
│   ├── fetch_analytics.py       # retention data -> hook insights
│   ├── generate_voice.py
│   ├── fetch_real_media.py
│   ├── sound_design.py
│   ├── mix_audio.py
│   ├── qa_check.py
│   ├── verify_mp4.py
│   ├── yt_auth.py               # shared OAuth for upload + analytics
│   └── upload_video.py
├── requirements.txt
└── LICENSE
```

Generated at runtime and never committed: `assets/`, `output/`, `assets_archive/`, `scripts/current_data.json`, `scripts/platform_metadata.json` (see [`.gitignore`](.gitignore)).

## Design notes

**Why agents instead of one big prompt.** Each stage in `agents/*.md` is narrow and single-responsibility: it knows its inputs, its output contract, and nothing else. A failure (a TTS call returning nothing, a render producing a truncated `.mp4`) is attributable to exactly one stage. Stages are independently improvable — the rendering stage went from MoviePy to three.js without touching how research or publishing work, because the interface between stages is a stable JSON file (`scripts/current_data.json`), not shared in-process state. And it creates a natural place for a quality gate: the QA Agent sits between asset generation and the (slow, expensive) video render specifically so a bad TTS clip, a missing photo or a broken shot list never wastes a render.

**Failure philosophy: never destroy a good state.** Two rules the orchestrator enforces on every run: (1) never overwrite a ready-but-unpublished render — if `output/final_short.mp4` already passed QA but couldn't be uploaded (e.g. an expired OAuth token), the next run must not regenerate new content over it; and (2) never upload an unverified file — `verify_mp4.py` runs a real ffmpeg decode pass before every upload, so a file with a missing `moov atom` (the signature of a render interrupted mid-write) fails loudly here instead of silently reaching YouTube as a broken video.

**Facts in, pixels out.** The LLM decides *what* is on screen (which document, which coordinates, which glyphs, which word triggers the red mark); deterministic code decides *how it looks*. That split is what keeps the output from reading as generated: the model never paints pixels, so it can't produce the uncanny hands, melted text and interchangeable moody stills that mark AI slop, and the series look stays identical from video to video.

**Topic memory lives outside the repo.** The orchestrator is expected to consult a persistent record of previously-produced topics before picking a new one, so the channel never repeats a story. That record is intentionally kept outside version control — it's operational state about *this specific channel's* publishing history, not source code. Anyone forking this repo for their own channel starts with no history and should wire up their own equivalent (a database, a flat file, a memory tool — the pipeline doesn't care how it's stored, only that a check happens before Stage 1).

## Known limitations & lessons learned

- **OAuth in "Testing" mode expires fast.** Until the Google Cloud OAuth consent screen is promoted to "Production," refresh tokens issued to this app's client expire every few days, even with `access_type=offline`. `InstalledAppFlow.run_local_server()` — the standard desktop OAuth flow — requires an interactive browser, so a headless/scheduled run has no way to recover from this on its own. The pipeline's response is intentionally conservative: detect the `invalid_grant` failure, stop before touching any files, and report that a human needs to re-authorize — it never retries blindly, regenerates content "to make progress," or archives anything until a real upload has succeeded.
- **The publish step is intentionally never fully autonomous.** Every upload is forced to `privacyStatus: private` — a human always reviews before a video goes public. The OAuth token carries three scopes — `youtube.upload`, `youtube.readonly` and `yt-analytics.readonly` — and nothing that can delete or edit existing videos or touch the rest of the account.

- **Facts are only as good as the research.** The renderer prints whatever the script says, so a wrong date or an unverified claim ends up on screen in a typeset document. The Content Agent is told to use real text only and the QA Agent checks stills for it, but there is no automated fact-check. Details that couldn't be confirmed are left out rather than softened.
- **Edge/Chrome is a hard dependency.** Rendering needs a Chromium-based browser with WebGL; `CHROME_PATH` overrides discovery.

## Roadmap

- Move scheduled runs off a local machine onto a small always-on server or CI runner — blocked on solving the OAuth-in-a-headless-environment problem above (likely: promote the app to Production, mint a long-lived refresh token once interactively, store it as an encrypted secret).
- Containerize the pipeline (Dockerfile) once the above is settled.
- More shot types (route maps, newspaper clippings, evidence boards) and a renderer smoke test in CI.

## Credits

[three.js](https://threejs.org) (MIT), [world-atlas](https://github.com/topojson/world-atlas) / Natural Earth (public domain), music: "Myst on the Moor" by Kevin MacLeod ([incompetech.com](https://incompetech.com)), licensed under Creative Commons By Attribution, archive photographs from Wikimedia Commons under their individual licenses — each video's description credits the images it uses.

## License

MIT — see [`LICENSE`](LICENSE).
