import subprocess
import sys

import imageio_ffmpeg

path = sys.argv[1]
ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
# ffmpeg decode pass: fails loudly on missing moov atom / truncated file
r = subprocess.run(
    [ffmpeg, "-v", "error", "-i", path, "-f", "null", "-"],
    capture_output=True,
    text=True,
)
print("decode stderr:", r.stderr.strip() or "(clean)")
print("decode returncode:", r.returncode)

from moviepy import VideoFileClip

clip = VideoFileClip(path)
print(f"duration: {clip.duration:.2f}s, size: {clip.size}, fps: {clip.fps}")
clip.close()
