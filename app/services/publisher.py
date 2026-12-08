"""Publish finished clips to YouTube Shorts with the YouTube Data API v3.

One-time setup:
1. Create an OAuth client ("Desktop app") in Google Cloud Console with the
   YouTube Data API v3 enabled and download ``client_secret.json``.
2. Run ``python -m app.cli auth-youtube --client-secrets client_secret.json``.
   The token is saved to ``<storage>/youtube_token.json`` and refreshed automatically.

Uploads of 60 s or less in a vertical/square format are treated as Shorts by YouTube;
``#Shorts`` is also added to the title/description.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from app.core.config import settings

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
Privacy = Literal["private", "unlisted", "public"]


class PublishError(RuntimeError):
    pass


@dataclass
class PublishResult:
    video_id: str
    url: str


def token_path() -> Path:
    return settings.storage_dir / "youtube_token.json"


def is_authorized() -> bool:
    return token_path().exists()


def authorize(client_secrets: Path, port: int = 0) -> Path:
    """Run the browser OAuth flow once and save the refresh token."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_secrets_file(str(client_secrets), SCOPES)
    creds = flow.run_local_server(port=port, open_browser=True)
    token_path().parent.mkdir(parents=True, exist_ok=True)
    token_path().write_text(creds.to_json(), encoding="utf-8")
    return token_path()


def _service():
    if not is_authorized():
        raise PublishError("YouTube is not connected. Run: python -m app.cli auth-youtube --client-secrets client_secret.json")
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    creds = Credentials.from_authorized_user_file(str(token_path()), SCOPES)
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
        token_path().write_text(creds.to_json(), encoding="utf-8")
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def shorts_body(title: str, description: str, hashtags: list[str], privacy: Privacy, language: str | None) -> dict:
    title = title.strip() or "ReelCut clip"
    if "#shorts" not in title.lower():
        title = (title[: 100 - len(" #Shorts")] + " #Shorts").strip()
    tags = [h.lstrip("#") for h in hashtags if h.strip("#")]
    desc = (description.strip() + "\n\n" + " ".join(hashtags)).strip()
    if "#shorts" not in desc.lower():
        desc += " #Shorts"
    snippet = {"title": title[:100], "description": desc[:5000], "tags": tags[:30], "categoryId": "22"}
    if language and language != "auto":
        snippet["defaultLanguage"] = snippet["defaultAudioLanguage"] = language
    return {
        "snippet": snippet,
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
    }


def upload_short(
    video: Path, title: str, description: str, hashtags: list[str],
    privacy: Privacy = "private", language: str | None = None, service=None,
) -> PublishResult:
    from googleapiclient.http import MediaFileUpload

    if not video.exists():
        raise PublishError(f"Clip not found: {video}")
    yt = service or _service()
    body = shorts_body(title, description, hashtags, privacy, language)
    media = MediaFileUpload(str(video), mimetype="video/mp4", chunksize=-1, resumable=True)
    request = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    try:
        response = None
        while response is None:
            _, response = request.next_chunk()
    except Exception as exc:  # googleapiclient.errors.HttpError and network errors
        raise PublishError(f"YouTube upload failed: {exc}") from exc
    vid = response["id"]
    return PublishResult(video_id=vid, url=f"https://youtube.com/shorts/{vid}")
