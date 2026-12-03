# Role: Quality Assurance (QA) Agent

Task: Gate the pipeline twice — once on the assets, once on the picture — and
send work back to the agent that owns the problem.

## 1. Assets gate (after 02_asset_agent, before rendering)
```
python scripts/qa_check.py
```
It validates the script (shot types and their parameters, cue words actually
spoken, shot variety, the closing `question` matching the narration), the
voice timeline (35-58 s, word timings present, no sub-1 s TTS failures),
`voice.wav` / `mix.wav` lengths, and that every `photo` shot has its photo and
credit. `PASS` → continue. `FAIL` → fix per the issue and re-run:
- script/schema issues → `01_content_agent` / `07_nlp_optimizer_agent`
- missing photo → rewrite that scene's visual (see `02_asset_agent.md` step 2)
- duration / TTS issues → trim narration, re-run `generate_voice.py` + `mix_audio.py`

`warnings` don't block, but a cue word that isn't spoken means that animation
falls back to a timer — fix it if it's the twist scene.

## 2. Visual QA (after the stills, before the full render)
Look at every `output/stills/scene*.jpg`. Fail the stills and send them back to
`03_editor_agent` if any frame has:
- text cut off by the frame edge (document lines, card names, captions, labels)
- the subtitle line colliding with on-screen text of the same size so neither reads
- a frame that is mostly blown-out white or mostly empty black with nothing to read
- a red mark (highlight, strike, pin, stamp) missing at the 95% still of a scene that defines one
- anything on screen that isn't a true fact about this case (a made-up quote set as a real letter, wrong coordinates, a wrong year)
- a photo that isn't actually of the subject named in the narration

## 3. Final file
`python scripts/verify_mp4.py output/final_short.mp4` must print `VERIFY: OK`.
Only then may `06` / `04` run.
