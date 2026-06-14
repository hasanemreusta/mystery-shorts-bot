"""YouTube Shorts uploader.

Reads scripts/platform_metadata.json (youtube section) and uploads
output/final_short.mp4 as PRIVATE Shorts. Requires scripts/client_secrets.json
(OAuth 2.0 desktop client). Token is cached in scripts/token.json.
"""
import json
import os
import sys

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

SCRIPT_DIR = os.path.dirname(__file__)
ROOT_DIR = os.path.join(SCRIPT_DIR, "..")
METADATA_PATH = os.path.join(SCRIPT_DIR, "platform_metadata.json")
VIDEO_PATH = os.path.join(ROOT_DIR, "output", "final_short.mp4")
CLIENT_SECRETS = os.path.join(SCRIPT_DIR, "client_secrets.json")
TOKEN_PATH = os.path.join(SCRIPT_DIR, "token.json")

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def get_authenticated_service():
    creds = None
    if os.path.exists(TOKEN_PATH):
        creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CLIENT_SECRETS):
                sys.exit(
                    f"ERROR: {CLIENT_SECRETS} not found.\n"
                    "Create a Desktop OAuth 2.0 client in Google Cloud Console "
                    "(YouTube Data API v3) and save the JSON as scripts/client_secrets.json."
                )
            flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRETS, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_PATH, "w", encoding="utf-8") as f:
            f.write(creds.to_json())
    return build("youtube", "v3", credentials=creds)


def upload():
    if not os.path.exists(VIDEO_PATH):
        sys.exit(f"ERROR: video missing at {VIDEO_PATH}")
    if not os.path.exists(METADATA_PATH):
        sys.exit(f"ERROR: metadata missing at {METADATA_PATH}")

    with open(METADATA_PATH, encoding="utf-8") as f:
        yt = json.load(f)["youtube"]

    body = {
        "snippet": {
            "title": yt["title"],
            "description": yt["description"],
            "tags": yt.get("tags", []),
            "categoryId": yt.get("categoryId", "24"),
        },
        "status": {
            "privacyStatus": yt.get("privacyStatus", "private"),
            "selfDeclaredMadeForKids": yt.get("madeForKids", False),
            "embeddable": True,
        },
    }

    youtube = get_authenticated_service()
    media = MediaFileUpload(VIDEO_PATH, mimetype="video/mp4", resumable=True, chunksize=4 * 1024 * 1024)

    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    print(f"Uploading {VIDEO_PATH} as PRIVATE Shorts...")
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
