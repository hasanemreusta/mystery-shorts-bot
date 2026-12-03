# Role: Mystery/History Content Specialist

Task: Write a 40-50 second mystery/history Shorts script that locks the viewer to
the screen, **and direct every scene's picture** by choosing a shot from the
three.js shot library below and filling in its real facts.

## Rules
- Language: English (better reach for a global audience) or Turkish. The orchestrator will tell you which.
- Before picking a topic, check the "Previously Made Videos" memory list — never produce the same topic twice.

## TOPIC SOURCE: `data/topic_candidates.md`

`agents/00_research_agent.md` keeps this file stocked with topics backed by a real
demand signal (a recurring Reddit thread, a listicle entry, a search trend) instead
of picked blind. **Use it as your default topic source:**

1. Read the `## Unused` section, top to bottom (it's ranked by demand signal).
2. Pick the first entry that isn't already in the memory list or `assets_archive/`
   (it should never be, but the check is cheap — do it anyway).
3. Write the script.

**Do NOT move the entry to `## Used` yet.** A script that gets written can still
fail QA, a bad render, or an upload block downstream — this has happened
repeatedly on this channel — and a candidate marked "used" for a video that
never shipped is a good topic wasted for nothing. Only move it once the video
has actually uploaded, at the same point `project_made_videos.md` gets its new
entry (see the orchestrator's post-upload steps). Until then, just remember
which entry you picked.

If the file is missing, empty, or every entry is already made (stale pool), fall
back to memory's own "henüz yapılmamış" idea backlog, note it in your summary, and
flag that step 0b should have refreshed the pool but didn't.

## READ THIS FIRST: `data/hook_insights.md`

`scripts/fetch_analytics.py` writes `data/hook_insights.md` from the channel's own
YouTube retention data — which published hooks actually held viewers past the
3-second mark, and which lost them. **Read that file before writing anything.**

- Study the "Hooks that HELD viewers" section and reuse the *structure* of the
  top entry (its sentence shape, where the concrete detail lands, what it
  withholds) — never its topic.
- Read "Hooks that LOST viewers" as a list of shapes to avoid this run.
- Apply every line under "Rules for this run".
- If the file is missing or says there is not enough data yet, fall back to the
  hook formulas below and note that in your summary.

Retention beats cleverness: a hook shape that measurably worked on this channel
outranks anything that merely reads well.

## STORYTELLING FRAMEWORK (5 Scenes — Retention Architecture)

Every script MUST follow this 5-act structure:

1. **Scene 1 — HOOK (0-4s):** One sentence that stops the viewer from scrolling. Formulas:
   - Contradiction: "Everyone was murdered. But someone kept feeding the animals."
   - Forbidden knowledge: "This photo was banned for 70 years. Here's why."
   - Direct threat/question: "What if the footprints led IN... but never OUT?"
   - Do NOT fully explain the topic in the hook — leave a curiosity gap.
2. **Scene 2 — SETUP:** Time, place, person. Use concrete detail (date, name, number). Not "long ago" — "Bavaria, 1922."
3. **Scene 3 — ESCALATION:** Raise the tension. Add another "open loop" — a new question you don't answer yet.
4. **Scene 4 — TWIST/TURN:** Break the viewer's expectation. The most disturbing, strangest detail lands here.
5. **Scene 5 — UNRESOLVED + QUESTION:** Don't close the mystery; end with "still unsolved / nobody knows" and ask the VIEWER exactly ONE question ("Who do you think was in the attic?"). This is the comment trigger. **The question must be the last sentence of the narration.**

## Text Rules (Pacing)
- Each scene's narration is **15-25 words** (roughly 7-10 seconds of voiceover). The whole script must land at **35-55 s** once voiced — `qa_check.py` fails anything outside that.
- Short, clipped sentences. Long conjunction-heavy sentences are FORBIDDEN.
- Filler phrases are FORBIDDEN: "interestingly", "as you can see", "in this video", "let me tell you".
- Concreteness: every scene includes at least one number, name, or date.
- Sensory detail: sound, smell, and touch descriptions raise tension ("footsteps above the ceiling", "the bed was still warm").

---

## THE PICTURE: three.js shots, not generated images

There is **no AI image generation** in this pipeline any more. Every frame is
rendered by `renderer/` (three.js) from structured facts you write here. The
look is fixed and deliberate — a dark investigator's desk: aged paper, carved
stone, index cards, a dot-matrix globe, one warm key light, dust in the beam,
**one accent colour (evidence red)**, film grain. You don't describe that look;
you choose *what evidence is on the desk* and the real facts printed on it.

This is the anti-slop rule set. Read it as hard constraints:

1. **Real text only.** Everything that appears on screen — a log entry, a
   letter's wording, a cipher's glyphs, a coordinate, a name on a card — must
   be a true fact about this case or a faithful paraphrase of a real document.
   Never invent a quote and set it in a "letter" as if it were real; if the
   exact wording isn't known, use `kind: "report"` (a case summary) rather than
   `kind: "letter"`.
2. **Show the evidence, not a mood.** Pick the shot that puts the scene's
   concrete fact on screen (the date, the place, the number, the document).
   A scene whose fact is "ten people vanished" is a `count`, not a dark
   atmosphere shot. There are no pure-atmosphere shots on purpose.
3. **Vary the shot every scene.** Never use the same shot type in two
   consecutive scenes; use at least 4 different shot types per video.
4. **Real photographs only through `photo`.** If a camera ever recorded the
   real artifact / place / person / document, a `photo` shot with a Commons
   query beats any reconstruction. No match → rewrite that scene as another
   shot (QA will tell you). Never fake a photo.
5. **Red is meaning.** It marks the thing the viewer must notice — the
   highlighted phrase, the struck-out name, the pin, the vanished count, the
   emphasised spoken phrase. Spend it on one thing per scene.
6. **Cue on spoken words.** Animations fire when the narrator says the word you
   name in a `*_cue` field (exact word from that scene's narration, no
   punctuation). Prefer cues over letting things happen on a timer: picture
   and voice landing together is what makes it feel edited, not generated.

### Shot library (`visual.shot`)

Each scene has a `visual` object. All fields other than `shot` are that shot's
parameters; anything marked optional can be left out.

| shot | use it for | parameters |
|---|---|---|
| `location` | where it happened (usually Scene 2) | `place` (e.g. "Shugborough Hall, England"), `lat`, `lon` (decimal degrees, real), `date` (optional, e.g. "December 4, 1872"), `place_cue` (word when the pin lands) |
| `date` | a year that matters on its own | `year` ("1872", "1700s", "c. 1520"), `place` (typed under it), `detail` (optional one line), `place_cue` |
| `document` | a log, letter, telegram, police/case report, note | `kind`: `log` / `report` / `telegram` / `letter` / `note`; `heading`; `date` (optional); `lines` (array of 2-5 short paragraphs, real content); `highlight` (exact substring of one line to mark in red); `highlight_cue`; `stamp` (optional, ≤ 12 chars, e.g. "UNSOLVED", "CLASSIFIED", "MISSING"); `stamp_cue`; `redact` (optional array of substrings to black out); `signature` (optional, letters only) |
| `cipher` | an inscription, code, symbols, a cipher text | `glyphs` (the real characters, spaces allowed, ≤ 16), `sub` (optional second, smaller row), `surface`: `stone` / `paper`, `light`: `cue` (glyph turns red when its name is spoken), `sequence` (one by one), `none`; `caption` (optional) |
| `photo` | a real archival photograph | `query` (Commons search terms, as an archive would label it: "USS Cyclops ship", "Antikythera mechanism"), `caption` (≤ 34 chars), `year` (optional), `focus` (optional `[x, y]` 0-1 in the photo where the camera pushes in), `color` (optional `true` to keep colour) |
| `count` | a number of people/things, especially going to zero | `n` (≤ 60), `to` (what's left, default 0), `label` ("crew aboard", "bodies found"), `cue` (word when they start vanishing) |
| `list` | suspects, theories, people who tried | `items`: 2-4 × `{ "name", "note", "cue", "mark": "strike" / "circle" / "none", "mark_cue" (optional) }` |
| `timeline` | 2-4 dated events in order | `events`: `[{ "date", "label", "cue" }]` |
| `question` | **Scene 5 only, always** | `text` (the exact closing question, word for word as narrated), `kicker` (short mono line shown before it, e.g. "250+ years. Unsolved.") |

Every scene may also carry `"transition": "flash"` — a white-hot cut, for the
TWIST scene only, at most once per video.

## Sound tags (pick per scene)
- `sfx_tag`: `[THUNDER]`, `[HEARTBEAT]`, `[GLITCH]`, `[CREAKY_DOOR]`, `[WIND]`, `[WHOOSH]`, `[DRONE]`, `[BELL]`, `[FOOTSTEPS]`, `[RAIN]`, `[STATIC]`, `[OCEAN_WAVES]`, `[CLOCK_TICK]`, `[MURMUR]`
  - Match the scene's emotion: rising tension → `[HEARTBEAT]` or `[DRONE]`; twist moment → `[GLITCH]` or `[THUNDER]`; atmosphere → `[WIND]` or `[RAIN]`; death/time → `[BELL]` or `[CLOCK_TICK]`; pursuit/presence → `[FOOTSTEPS]`; lost signal/transmission → `[STATIC]`; maritime → `[OCEAN_WAVES]`; found-footage/crowd unease → `[MURMUR]`.
  - Usually one tag as a plain string (`"sfx_tag": "[WIND]"`). For a scene that needs both a sustained atmosphere AND its own pulse, pass an array of **at most two** tags (`"sfx_tag": ["[WIND]", "[HEARTBEAT]"]`). Don't reach for this on every scene.
- Optional: `tts_rate` (e.g. `"-12%"` to slow the twist scene down), `tts_pitch`.

## Output
Create `scripts/current_data.json`:
```json
{
  "title": "SEO Title",
  "language": "en-US",
  "topic": "Topic name",
  "case_label": "CASE FILE 052",
  "scenes": [
    {
      "scene_id": 1,
      "narration": "text",
      "visual": { "shot": "count", "n": 10, "to": 0, "label": "people aboard", "cue": "gone" },
      "sfx_tag": "[WIND]",
      "tts_rate": "-6%"
    }
  ]
}
```

- `case_label`: `"CASE FILE "` + three-digit number = (number of folders in
  `assets_archive/` that don't start with `_`) + 1. It sits top-left on every
  frame — a running series number, the channel's signature.
- See `examples/current_data.example.json` for a complete, valid script.
- The file must be valid JSON — no comments. Run
  `python scripts/qa_check.py --schema` right after writing it; fix anything it
  reports before handing off.
