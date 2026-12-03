"""QA gate for the three.js pipeline.

    python scripts/qa_check.py --schema   # script only (run right after 01/07)
    python scripts/qa_check.py            # script + voice/timeline/mix/photos

Prints a JSON report; exit code 0 on PASS, 1 on FAIL. `issues` fail the gate,
`warnings` don't (they're things a human editor would still fix if cheap).
The visual half of QA - looking at the stills - is in agents/05_qa_agent.md.
"""
import json
import os
import re
import sys
import wave

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(SCRIPT_DIR, "..")
DATA_PATH = os.path.join(SCRIPT_DIR, "current_data.json")
ASSETS = os.path.join(ROOT, "assets")

SHOTS = {"location", "date", "document", "cipher", "photo", "count", "list", "timeline", "question"}
DOC_KINDS = {"log", "report", "telegram", "letter", "note"}
SFX = {"[THUNDER]", "[HEARTBEAT]", "[GLITCH]", "[CREAKY_DOOR]", "[WIND]", "[WHOOSH]", "[DRONE]",
       "[BELL]", "[FOOTSTEPS]", "[RAIN]", "[STATIC]", "[OCEAN_WAVES]", "[CLOCK_TICK]", "[MURMUR]"}
DURATION = (35.0, 58.0)


def norm(s):
    return re.sub(r"[^0-9a-z]", "", str(s).lower())


def words_of(text):
    return [norm(w) for w in re.sub(r"\*\*", "", text).split() if norm(w)]


def check_schema(data, issues, warnings):
    scenes = data.get("scenes") or []
    for key in ("title", "topic"):
        if not data.get(key):
            issues.append(f"missing top-level '{key}'")
    if len(scenes) != 5:
        issues.append(f"expected 5 scenes, got {len(scenes)}")
    shots = []
    flashes = 0
    for i, sc in enumerate(scenes):
        sid = sc.get("scene_id", i + 1)
        p = f"scene {sid}"
        narr = sc.get("narration", "")
        spoken = words_of(narr)
        if not 8 <= len(spoken) <= 32:
            warnings.append(f"{p}: {len(spoken)} words (target 15-25)")
        if narr.count("**") % 2:
            issues.append(f"{p}: unbalanced ** emphasis markers")
        v = sc.get("visual")
        if not isinstance(v, dict) or v.get("shot") not in SHOTS:
            issues.append(f"{p}: visual.shot must be one of {sorted(SHOTS)}")
            shots.append(None)
            continue
        shot = v["shot"]
        shots.append(shot)
        if sc.get("transition") == "flash":
            flashes += 1
        tags = sc.get("sfx_tag", "")
        tags = tags if isinstance(tags, list) else [tags]
        for t in tags:
            if t and t.upper() not in SFX:
                issues.append(f"{p}: unknown sfx_tag {t}")
        if len(tags) > 2:
            issues.append(f"{p}: at most two sfx tags")

        def need(*keys):
            for k in keys:
                if v.get(k) in (None, "", []):
                    issues.append(f"{p} ({shot}): missing '{k}'")

        def cue(val, where):
            if val and norm(val) and norm(val) not in "".join(spoken) and norm(val) not in spoken:
                warnings.append(f"{p} ({shot}): {where} '{val}' is not spoken in this scene - falls back to a timer")

        if shot == "location":
            need("place", "lat", "lon")
            try:
                if not (-90 <= float(v.get("lat")) <= 90 and -180 <= float(v.get("lon")) <= 180):
                    issues.append(f"{p}: lat/lon out of range")
            except (TypeError, ValueError):
                issues.append(f"{p}: lat/lon must be numbers")
            cue(v.get("place_cue"), "place_cue")
        elif shot == "date":
            need("year")
            cue(v.get("place_cue"), "place_cue")
        elif shot == "document":
            need("kind", "lines")
            if v.get("kind") not in DOC_KINDS:
                issues.append(f"{p}: document kind must be one of {sorted(DOC_KINDS)}")
            lines = v.get("lines") or []
            if not isinstance(lines, list) or not 1 <= len(lines) <= 6:
                issues.append(f"{p}: document lines must be a list of 1-6 strings")
            hl = v.get("highlight")
            if hl and not any(hl.lower() in str(l).lower() for l in lines):
                issues.append(f"{p}: highlight '{hl}' is not a substring of any line")
            if v.get("stamp") and len(v["stamp"]) > 14:
                issues.append(f"{p}: stamp longer than 14 chars")
            cue(v.get("highlight_cue"), "highlight_cue")
            cue(v.get("stamp_cue"), "stamp_cue")
        elif shot == "cipher":
            need("glyphs")
            if len(str(v.get("glyphs", ""))) > 24:
                issues.append(f"{p}: glyphs longer than 24 chars")
        elif shot == "photo":
            need("query", "caption")
        elif shot == "count":
            need("n", "label")
            try:
                n, to = int(v.get("n")), int(v.get("to", 0))
                if not (1 <= n <= 60 and 0 <= to <= n):
                    issues.append(f"{p}: need 1 <= n <= 60 and 0 <= to <= n")
            except (TypeError, ValueError):
                issues.append(f"{p}: n/to must be integers")
            cue(v.get("cue"), "cue")
        elif shot == "list":
            items = v.get("items") or []
            if not 2 <= len(items) <= 5:
                issues.append(f"{p}: list needs 2-5 items")
            for it in items:
                if not it.get("name"):
                    issues.append(f"{p}: list item without name")
                if it.get("mark", "none") not in ("strike", "circle", "none"):
                    issues.append(f"{p}: list mark must be strike/circle/none")
                cue(it.get("cue"), "item cue")
                cue(it.get("mark_cue"), "mark_cue")
        elif shot == "timeline":
            evs = v.get("events") or []
            if not 2 <= len(evs) <= 5:
                issues.append(f"{p}: timeline needs 2-5 events")
            for ev in evs:
                if not ev.get("date") or not ev.get("label"):
                    issues.append(f"{p}: timeline event needs date + label")
                cue(ev.get("cue"), "event cue")
        elif shot == "question":
            need("text")
            if i != len(scenes) - 1:
                issues.append(f"{p}: 'question' must be the last scene")
            q = words_of(v.get("text", ""))
            if q and spoken[-len(q):] != q:
                issues.append(f"{p}: question text must be the last words of the narration, verbatim")

    if shots and shots[-1] != "question":
        issues.append("last scene must use the 'question' shot")
    for a, b in zip(shots, shots[1:]):
        if a and a == b:
            issues.append(f"same shot '{a}' in two consecutive scenes")
    if len({s for s in shots if s}) < 4:
        issues.append(f"only {len({s for s in shots if s})} distinct shot types (need >= 4)")
    if flashes > 1:
        issues.append("more than one flash transition")
    return shots


def check_assets(data, shots, issues, warnings, report):
    tl_path = os.path.join(ASSETS, "timeline.json")
    if not os.path.exists(tl_path):
        issues.append("assets/timeline.json missing - run generate_voice.py")
        return
    with open(tl_path, encoding="utf-8") as f:
        tl = json.load(f)
    ids = [s["scene_id"] for s in data["scenes"]]
    if [s["scene_id"] for s in tl["scenes"]] != ids:
        issues.append("timeline.json scenes don't match current_data.json - re-run generate_voice.py")
    for s in tl["scenes"]:
        if not s["words"]:
            issues.append(f"scene {s['scene_id']}: no word timings")
        if s["voice_end"] - s["voice_start"] < 1.0:
            issues.append(f"scene {s['scene_id']}: voice shorter than 1 s (TTS failure)")
    report["total_duration"] = tl["total"]
    if not DURATION[0] <= tl["total"] <= DURATION[1]:
        issues.append(f"total {tl['total']:.1f}s outside {DURATION[0]:.0f}-{DURATION[1]:.0f}s")

    for name in ("voice.wav", "mix.wav"):
        p = os.path.join(ASSETS, name)
        if not os.path.exists(p):
            issues.append(f"assets/{name} missing")
            continue
        with wave.open(p, "rb") as w:
            secs = w.getnframes() / w.getframerate()
        if abs(secs - tl["total"]) > 0.5:
            issues.append(f"assets/{name} is {secs:.1f}s but the timeline is {tl['total']:.1f}s")

    credits = {}
    cp = os.path.join(ASSETS, "media_credits.json")
    if os.path.exists(cp):
        with open(cp, encoding="utf-8") as f:
            credits = json.load(f)
    for sc, shot in zip(data["scenes"], shots):
        if shot != "photo":
            continue
        sid = sc["scene_id"]
        if not any(os.path.exists(os.path.join(ASSETS, f"photo_{sid}.{e}")) for e in ("jpg", "jpeg", "png", "webp")):
            issues.append(f"scene {sid}: photo shot but no photo fetched - rewrite it as another shot")
        elif str(sid) not in credits:
            issues.append(f"scene {sid}: photo has no media_credits.json entry")


def main():
    schema_only = "--schema" in sys.argv
    with open(DATA_PATH, encoding="utf-8") as f:
        data = json.load(f)
    issues, warnings = [], []
    report = {"mode": "schema" if schema_only else "full"}
    shots = check_schema(data, issues, warnings)
    report["shots"] = shots
    if not schema_only and not issues:
        check_assets(data, shots, issues, warnings, report)
    report["issues"], report["warnings"] = issues, warnings
    report["status"] = "PASS" if not issues else "FAIL"
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if not issues else 1


if __name__ == "__main__":
    sys.exit(main())
