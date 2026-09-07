"""Shared Google OAuth for every YouTube-touching script in this repo.

One token (scripts/token.json) now carries three scopes:

  youtube.upload            - upload_video.py publishes Shorts
  youtube.readonly          - fetch_analytics.py lists the channel's uploads
  yt-analytics.readonly     - fetch_analytics.py reads views/retention

The upload-only tokens minted before the analytics feedback loop existed do NOT
carry the last two. They keep working for uploads, but any analytics call fails
with HTTP 403 "insufficient authentication scopes". Re-consent once, in an
INTERACTIVE terminal, to mint a token with all three:

    python scripts/yt_auth.py --reauth

The old token is backed up next to it before being replaced, so a failed
re-consent can never leave the uploader without credentials.
"""
import os
import shutil
import sys
import time

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CLIENT_SECRETS = os.path.join(SCRIPT_DIR, "client_secrets.json")
TOKEN_PATH = os.path.join(SCRIPT_DIR, "token.json")

UPLOAD_SCOPE = "https://www.googleapis.com/auth/youtube.upload"
READ_SCOPE = "https://www.googleapis.com/auth/youtube.readonly"
ANALYTICS_SCOPE = "https://www.googleapis.com/auth/yt-analytics.readonly"

ALL_SCOPES = [UPLOAD_SCOPE, READ_SCOPE, ANALYTICS_SCOPE]


class ScopeError(RuntimeError):
    """Cached token predates a scope this caller needs."""


def _save(creds):
    if os.path.exists(TOKEN_PATH):
        shutil.copy2(TOKEN_PATH, f"{TOKEN_PATH}.bak")
    with open(TOKEN_PATH, "w", encoding="utf-8") as f:
        f.write(creds.to_json())


def _consent(scopes):
    if not os.path.exists(CLIENT_SECRETS):
        sys.exit(
            f"ERROR: {CLIENT_SECRETS} not found.\n"
            "Create a Desktop OAuth 2.0 client in Google Cloud Console "
            "(YouTube Data API v3 + YouTube Analytics API) and save the JSON there."
        )
    flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRETS, scopes)
    creds = flow.run_local_server(port=0)
    _save(creds)
    return creds


def get_credentials(required_scopes=None, allow_consent=True):
    """Return credentials covering required_scopes.

    allow_consent=False makes this raise ScopeError instead of opening a
    browser - use it from the unattended daily run, which has no one to click
    through Google's consent screen.
    """
    required = list(required_scopes or ALL_SCOPES)
    creds = None

    if os.path.exists(TOKEN_PATH):
        # Load without scope filtering so we can inspect what the token really has.
        creds = Credentials.from_authorized_user_file(TOKEN_PATH)
        missing = [s for s in required if s not in (creds.scopes or [])]
        if missing:
            if not allow_consent:
                raise ScopeError(
                    "scripts/token.json is missing scope(s): "
                    + ", ".join(missing)
                    + "\nRun `python scripts/yt_auth.py --reauth` in an interactive terminal once."
                )
            print(f"Token is missing {len(missing)} scope(s); re-consent required.")
            creds = None

    if creds and creds.valid:
        return creds

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            _save(creds)
            return creds
        except Exception as e:  # invalid_grant: consent revoked / test-mode expiry
            if not allow_consent:
                raise ScopeError(f"token refresh failed ({e}); interactive re-consent required.")
            print(f"Token refresh failed ({e}); falling back to consent flow.")

    if not allow_consent:
        raise ScopeError("no usable token and consent is disabled in this session.")

    # Always request the full set, so one consent covers upload AND analytics.
    return _consent(ALL_SCOPES)


def youtube_data(allow_consent=True):
    creds = get_credentials([UPLOAD_SCOPE], allow_consent=allow_consent)
    return build("youtube", "v3", credentials=creds)


def youtube_read(allow_consent=True):
    creds = get_credentials([READ_SCOPE], allow_consent=allow_consent)
    return build("youtube", "v3", credentials=creds)


def youtube_analytics(allow_consent=True):
    creds = get_credentials([READ_SCOPE, ANALYTICS_SCOPE], allow_consent=allow_consent)
    return (
        build("youtube", "v3", credentials=creds),
        build("youtubeAnalytics", "v2", credentials=creds),
    )


if __name__ == "__main__":
    if "--reauth" in sys.argv:
        if os.path.exists(TOKEN_PATH):
            stamp = time.strftime("%Y-%m-%d")
            shutil.copy2(TOKEN_PATH, f"{TOKEN_PATH}.pre-analytics-{stamp}.bak")
            os.remove(TOKEN_PATH)
            print(f"Backed up old token to token.json.pre-analytics-{stamp}.bak")
        _consent(ALL_SCOPES)
        print("Token minted with upload + readonly + analytics scopes.")
    else:
        creds = get_credentials()
        print("Scopes on scripts/token.json:")
        for s in creds.scopes or []:
            print(f"  {s}")
