"""YouTube Shorts uploader.

Reads scripts/platform_metadata.json (youtube section) and uploads
output/final_short.mp4 as PRIVATE Shorts. Credentials come from
scripts/yt_auth.py, which shares one token with scripts/fetch_analytics.py.
"""
import json
import os
import sys

from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yt_auth  # noqa: E402

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.join(SCRIPT_DIR, "..")
METADATA_PATH = os.path.join(SCRIPT_DIR, "platform_metadata.json")
VIDEO_PATH = os.path.join(ROOT_DIR, "output", "final_short.mp4")


def upload():
    if not os.path.exists(VIDEO_PATH):
        sys.exit(f"ERROR: video missing at {VIDEO_PATH}")
    if not os.path.exists(METADATA_PATH):
        sys.exit(f"ERROR: metadata missing at {METADATA_PATH}")

    with open(METADATA_PATH, encoding="utf-8") as f:
        yt = json.load(f)["youtube"]

    privacy = yt.get("privacyStatus", "private")
    body = {
        "snippet": {
            "title": yt["title"],
            "description": yt["description"],
            "tags": yt.get("tags", []),
            "categoryId": yt.get("categoryId", "24"),
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": yt.get("madeForKids", False),
            "embeddable": True,
        },
    }

    youtube = yt_auth.youtube_data()
    media = MediaFileUpload(VIDEO_PATH, mimetype="video/mp4", resumable=True, chunksize=4 * 1024 * 1024)

    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    print(f"Uploading {VIDEO_PATH} as {privacy.upper()} Shorts...")
    response = None
    try:
        while response is None:
            status, response = request.next_chunk()
            if status:
                print(f"  {int(status.progress() * 100)}%")
        vid = response["id"]
        print(f"Uploaded. Video ID: {vid}")
        print(f"https://youtube.com/shorts/{vid}")
    except HttpError as e:
        sys.exit(f"YouTube API error: {e}")


if __name__ == "__main__":
    upload()
