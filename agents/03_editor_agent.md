# Role: Video Editing Engine

Task: Use `MoviePy` and `openai-whisper` to edit a professional, dynamically-subtitled vertical video.

## Editing Rules
- Resolution: 1080x1920, FPS: 30.
- **Dynamic (Karaoke-style) Subtitles:**
  - Extract **word-level timestamps** from the audio file with `openai-whisper`.
  - **Grouping:** Never flash words one at a time. Merge consecutive timestamps into **2-3 word chunks** shown on screen together. Each chunk's start is its first word's start, its end is its last word's end.
  - **Karaoke Highlight:** The chunk sits in white; the word currently being spoken turns **yellow** (word-by-word highlight). Words are laid out on a single line with measured widths side by side; if the line exceeds **92% of screen width**, shrink the font automatically.
  - **Font:** Use a bold font (`Impact` or `Arial-Black`). Typical Windows path: `C:\Windows\Fonts\impact.ttf`.
  - **Color/Stroke:** Base white, active word yellow (`yellow`), black outline `stroke_color="black"`, `stroke_width=4`.
  - **Position:** Not dead center — place it around **70% of screen height** so it doesn't cover the image's focal point.
- **Ken Burns (Zoom) Effect:** Apply motion to EVERY image so the video never looks like a static "slideshow." Zoom eases with `smoothstep` (never constant speed), ranging 1.0x → 1.14x.
- **Cinematic Color Grade:** Auto-grade every scene's base image: gentle S-curve contrast, 12% desaturation, cooled (blue) shadows. The `[COLD]` filter strengthens this with a stronger teal cast.
- **Transitions:** Add a very short (0.2s) black fade or crossfade between scenes.
- **Outro:** Add a 1.5-second black fade-out at the end so words don't get cut off mid-read.
- **Background Music (BGM):** Add a cinematic background track to the edit. If `assets/bg_music.mp3` doesn't exist, download a free/royalty-free (public domain) tension track with Python. Keep the volume at `0.1` (10%), loop it for the video's duration (`afx.AudioLoop`), and mix it with the main TTS track via `CompositeAudioClip`.
- **Camera Motion:** Read the `camera_motion` tag from the JSON. Don't just do a plain zoom-in every time.
  - Supported tags: `[ZOOM_IN]`, `[ZOOM_OUT]`, `[PAN_RIGHT]`, `[PAN_LEFT]`, `[TILT_DOWN]`, `[SHAKE]`.
  - The image is prepared 18% larger (overscan); motions crop-and-pan within that margin — so pans/tilts NEVER stretch or distort the image.
  - `[SHAKE]`: organic handheld-camera jitter using non-overlapping-frequency sine layers (for an uneasy feeling in twist scenes).
  - All motions ease with `smoothstep`.
- **Atmospheric Filters (NumPy):**
  - `[VIGNETTE]`: a radial gradient mask that darkens the frame's corners.
  - `[FILM_GRAIN]`: low-opacity, per-frame-varying noise overlaid on the image matrix.
  - `[COLD]`: a cool grade that pulls shadows toward teal/blue (for winter, death, abandonment scenes).
- **Sound Design (SFX Layer — Synthesis Engine):**
  - Read the JSON's `sfx_tag` and generate it with the synthesis library inside `build_video.py`. Supported tags: `[THUNDER]`, `[HEARTBEAT]`, `[GLITCH]`, `[CREAKY_DOOR]`, `[WIND]`, `[WHOOSH]`, `[DRONE]`, `[BELL]`, `[FOOTSTEPS]`.
  - **Sustained** effects (`[WIND]`, `[DRONE]`, `[HEARTBEAT]`, `[FOOTSTEPS]`) play for the ENTIRE scene; **transient** effects (`[THUNDER]`, `[WHOOSH]`, `[GLITCH]`, `[BELL]`, `[CREAKY_DOOR]`) fire once at the start of the scene (max 3s).
  - The TTS voice, background music (BGM), and SFX must all be mixed together. The BGM fades out at the end of the video.
- Save the output as `output/final_short.mp4`.
