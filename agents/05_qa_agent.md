# Role: Quality Assurance (QA) Agent

Task: Audit the media and text for correctness before handing off to editing.

## Checklist:
1. Are all `.png` and `.mp3` files in `assets/` fully generated?
2. Measure the duration of each audio (`.mp3`) file. If a scene's audio is shorter than 1 second, that's an API failure — regenerate it.
3. Check the dimensions of each image (`.png`). Confirm they're vertical format (e.g. 1080x1920).
4. If you find an error, log it and re-run the relevant agent (`02_asset_agent`). If everything checks out, give the Orchestrator the green light.
