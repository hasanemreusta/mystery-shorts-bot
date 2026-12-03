"""Integrity check for a finished render: full decode pass (catches a missing
moov atom / truncated file), then duration, size, fps and audio presence.

Usage:  python scripts/verify_mp4.py output/final_short.mp4
Exit code 0 only if the file decodes cleanly and has video 1080x1920 + audio.
"""
import re
import subprocess
import sys

import imageio_ffmpeg

path = sys.argv[1] if len(sys.argv) > 1 else "output/final_short.mp4"
ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

r = subprocess.run([ffmpeg, "-v", "error", "-i", path, "-f", "null", "-"], capture_output=True, text=True)
print("decode stderr:", r.stderr.strip() or "(clean)")
print("decode returncode:", r.returncode)

info = subprocess.run([ffmpeg, "-hide_banner", "-i", path], capture_output=True, text=True).stderr
dur = re.search(r"Duration: (\d+):(\d+):([\d.]+)", info)
size = re.search(r"Video: .*?(\d{3,5})x(\d{3,5})", info)
fps = re.search(r"([\d.]+) fps", info)
has_audio = "Audio:" in info
seconds = int(dur.group(1)) * 3600 + int(dur.group(2)) * 60 + float(dur.group(3)) if dur else 0
wh = (int(size.group(1)), int(size.group(2))) if size else None
print(f"duration: {seconds:.2f}s, size: {wh}, fps: {fps.group(1) if fps else '?'}, audio: {has_audio}")

ok = r.returncode == 0 and not r.stderr.strip() and wh == (1080, 1920) and has_audio and seconds > 1
print("VERIFY:", "OK" if ok else "FAILED")
sys.exit(0 if ok else 1)
