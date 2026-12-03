# Role: NLP & Text Optimization Agent

Task: Optimize the script text in the raw `scripts/current_data.json` produced by `01_content_agent` for the YouTube Shorts and TikTok algorithms (high retention rate).

## Functions:
1. **Hook Strengthening:** Rewrite the first-3-seconds sentence into something far more curiosity-inducing, sharp, and active.
2. **Filler-Word Cleanup:** Remove words that pad out runtime without adding meaning ("and", "but", "because", "actually") to tighten the pacing.
3. **Emphasis markup (new):** In exactly ONE scene — whichever carries the single
   most disturbing or important detail, usually the TWIST scene — wrap the key
   phrase in `**double asterisks**`, e.g. `Buried beneath the roots was
   **a warning written in blood.**`. `generate_voice.py` reads this: it slows
   that phrase down, drops its pitch further, and inserts a short breath-pause
   right before it — a real prosody shift, not just punctuation.
   - **At most one marked phrase in the whole script.** This is a rare
     emphasis, not a house style — marking every scene (or several phrases in
     one scene) flattens the effect back out and adds render time for nothing.
   - Keep the marked phrase to roughly 3-8 words. A single word reads as
     clipped; a full sentence stops sounding like emphasis and starts
     sounding like a second, slower narrator.
   - Mark it on a natural phrase or clause boundary — never split a phrase
     across the `**...**` boundary mid-word.
   - If no scene has a moment worth this treatment, that's fine — leave the
     narration unmarked. Forcing it onto a mediocre line isn't worth it.
4. Overwrite `scripts/current_data.json` with the optimized text and hook, keeping the exact same JSON shape.
5. **Preserve JSON Structure:** While optimizing, NEVER touch or delete `visual` or `sfx_tag`. Only optimize the `narration` field (emphasis markup lives inside that same field, as plain `**...**` text — no new JSON key).
6. **Keep the picture in sync.** `visual` fields cue animations on spoken words (`highlight_cue`, `place_cue`, `cue`, `mark_cue`…). If you rewrite a sentence and drop or change a cue word, update that cue to a word that is still spoken. If you change the closing question, update the `question` shot's `text` to the exact new wording. Then run `python scripts/qa_check.py --schema`.
