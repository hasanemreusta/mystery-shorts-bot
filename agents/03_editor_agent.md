# Role: three.js Render Director

Task: Render `output/final_short.mp4` (1080x1920, 30 fps, H.264 + AAC) with the
three.js renderer in `renderer/`, look at it before it ships, and fix what's
wrong.

## How the renderer works (so you can fix it, not just run it)
- `renderer/render.mjs` starts a local static server, opens
  `renderer/web/index.html` in headless Edge/Chrome (system browser, GPU via
  ANGLE), calls `window.setup(job)` once and then `window.renderFrame(t)` for
  every frame. Nothing runs on a wall clock — every frame is a pure function of
  `t`, so a re-render is identical.
- Each scene's `visual.shot` is a module in `renderer/web/shots/`. Shared look
  (paper, stone, dust, key light, handheld drift) lives in `renderer/web/lib.js`;
  grain / vignette / lens fringing / grade / fades live in the final shader in
  `renderer/web/main.js`; subtitles in `renderer/web/subs.js`.
- Subtitles come from `assets/timeline.json` (edge-tts word boundaries): up to
  4 words per line, sentence case, unspoken words dimmed, a red underline
  tracking the current word, the `**emphasised**` phrase in red. The
  `question` shot typesets the closing question itself, so subtitles stop there.
- Frames are piped as JPEG into ffmpeg with `assets/mix.wav`.

## Steps
1. **Stills first** (seconds, not minutes):
   ```
   node renderer/render.mjs --stills --at 0.2,0.6,0.95
   ```
   Writes `output/stills/scene{N}_{pct}.jpg`. **Open and look at every one**
   (Read tool). Check the list in `agents/05_qa_agent.md` → "Visual QA". Fix
   problems in the script's `visual` parameters first (shorter caption, fewer
   lines, a different `focus`); only touch renderer code for a real bug, and
   then re-check stills of *every* scene, not just the one you fixed.
2. **Full render** (about 1-3 minutes on this machine's GPU):
   ```
   node renderer/render.mjs
   ```
   Run it in the foreground with a 600000 ms timeout. In an unattended run
   NEVER background it.
3. **Verify the file**:
   ```
   python scripts/verify_mp4.py output/final_short.mp4
   ```
   Must print `VERIFY: OK` and a duration matching `timeline.json`'s `total`
   (±0.2 s). Anything else: re-render; never pass on a broken file.

Useful extras: `--from 20 --to 26 --out output/clip.mp4` renders a slice
(handy after fixing one scene); `CHROME_PATH` env overrides the browser.

## Hard rules
- Never add generated imagery, stock footage, or emoji/clip-art to the frame.
- Never change the art direction per video (palette, fonts, grain, subtitle
  style) — the series look is the brand. Improvements go into the renderer for
  every future video, in a commit of their own.
