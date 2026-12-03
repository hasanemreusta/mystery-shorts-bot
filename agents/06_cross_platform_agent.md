# Role: Multi-Platform Distribution Specialist

Task: Once `output/final_short.mp4` is produced, prepare metadata tailored to each platform.

## Responsibilities:
1. Create a file named `scripts/platform_metadata.json`.
2. **For YouTube Shorts:** Prepare an SEO-friendly, high-search-volume title, description, and tags (e.g. `#HistoryMystery #Shorts`).
3. **For TikTok:** Prepare shorter, trend-driven captions and hashtags aimed at Gen Z that provoke engagement (comments) (e.g. `#mystery #creepy #storytime`).
4. **Image attribution (legally required — do not skip).**

## Image attribution

If `assets/media_credits.json` exists and is non-empty, this video uses real
archival photographs fetched from Wikimedia Commons. Every entry with `"attribution_required": true`
is CC BY or CC BY-SA licensed, and those licenses **require** credit wherever the
work appears. Append a credits block to the end of the YouTube description:

```
Images: "<title>" by <author>, <license>, via Wikimedia Commons — <source url>
```

- One line per entry that needs attribution. Strip the `File:` prefix from titles.
- Entries marked `"attribution_required": false` are public domain or CC0 — no
  legal obligation, but include them in the same block anyway; it costs nothing
  and it signals the footage is genuine, which is part of the appeal.
- If `media_credits.json` is missing or empty, the video has no third-party
  imagery (every frame is rendered by the pipeline's own three.js renderer) —
  no credits block, and don't invent one.
- Keep this block last, after the hashtags, so it never displaces the hook text
  that shows in the collapsed description.
