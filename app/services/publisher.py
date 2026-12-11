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
# Asked for on new connections: read stats/trends and save clips to Google Drive (Pro, free).
EXTRA_SCOPES = ["https://www.googleapis.com/auth/youtube.readonly", "https://www.googleapis.com/auth/drive.file"]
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

    flow = InstalledAppFlow.from_client_secrets_file(str(client_secrets), SCOPES + EXTRA_SCOPES)
    creds = flow.run_local_server(port=port, open_browser=True)
    token_path().parent.mkdir(parents=True, exist_ok=True)
    token_path().write_text(creds.to_json(), encoding="utf-8")
    return token_path()


# --- Connect from the web UI ------------------------------------------------
# The user uploads the client_secret.json from Google Cloud once, then clicks
# "Connect YouTube". Google redirects back to /youtube/callback on this computer.

_pending: dict[str, object] = {}  # OAuth state -> Flow (keeps the PKCE verifier)


def client_path() -> Path:
    return settings.storage_dir / "youtube_client.json"


def has_client() -> bool:
    return client_path().exists()


def save_client(raw: bytes) -> None:
    """Validate and store an OAuth client file downloaded from Google Cloud."""
    import json

    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise PublishError("That file is not valid JSON. Download the OAuth client file again.") from exc
    conf = data.get("installed") or data.get("web") if isinstance(data, dict) else None
    if not conf or not conf.get("client_id") or not conf.get("client_secret"):
        raise PublishError("This is not an OAuth client file. Create a 'Desktop app' OAuth client and download it.")
    client_path().parent.mkdir(parents=True, exist_ok=True)
    client_path().write_bytes(raw)


def _flow(redirect_uri: str):
    import os

    from google_auth_oauthlib.flow import Flow

    os.environ.setdefault("OAUTHLIB_INSECURE_TRANSPORT", "1")  # callback is plain http on localhost
    return Flow.from_client_secrets_file(str(client_path()), SCOPES + EXTRA_SCOPES, redirect_uri=redirect_uri)


def start_auth(redirect_uri: str) -> str:
    """Return Google's consent URL for the browser to open."""
    if not has_client():
        raise PublishError("Upload your client_secret.json first.")
    flow = _flow(redirect_uri)
    url, state = flow.authorization_url(access_type="offline", prompt="consent", include_granted_scopes="true")
    _pending[state] = flow
    return url


def finish_auth(state: str, code: str) -> None:
    flow = _pending.pop(state, None)
    if flow is None:
        raise PublishError("This sign-in link expired. Click Connect YouTube again.")
    try:
        flow.fetch_token(code=code)
    except Exception as exc:
        raise PublishError(f"Google sign-in failed: {exc}") from exc
    token_path().parent.mkdir(parents=True, exist_ok=True)
    token_path().write_text(flow.credentials.to_json(), encoding="utf-8")


def disconnect() -> None:
    token_path().unlink(missing_ok=True)


def granted_scopes() -> set[str]:
    import json as _json

    try:
        data = _json.loads(token_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    sc = data.get("scopes") or data.get("scope") or SCOPES
    return set(sc.split() if isinstance(sc, str) else sc)


def credentials(need: str | None = None):
    """Saved Google credentials, refreshed. ``need`` is a scope the call requires."""
    if not is_authorized():
        raise PublishError("YouTube is not connected yet")
    if need and need not in granted_scopes():
        raise PublishError("Reconnect YouTube once to allow stats, trends and Google Drive (Disconnect, then Connect)")
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    creds = Credentials.from_authorized_user_file(str(token_path()), sorted(granted_scopes()))
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
        token_path().write_text(creds.to_json(), encoding="utf-8")
    return creds


def video_stats(urls: list[str]) -> dict[str, dict]:
    """Views, likes and comments for published Shorts (by URL)."""
    from googleapiclient.discovery import build

    ids = {u.rsplit("/", 1)[-1].split("=")[-1]: u for u in urls if u}
    if not ids:
        return {}
    yt = build("youtube", "v3", credentials=credentials(EXTRA_SCOPES[0]), cache_discovery=False)
    res = yt.videos().list(part="statistics", id=",".join(ids)).execute()
    return {ids[i["id"]]: {k: int(v) for k, v in i.get("statistics", {}).items() if v.isdigit()}
            for i in res.get("items", []) if i["id"] in ids}


def trending(region: str = "IN", limit: int = 15) -> list[dict]:
    """What is popular on YouTube right now in a region (title, channel, views, tags)."""
    from googleapiclient.discovery import build

    yt = build("youtube", "v3", credentials=credentials(EXTRA_SCOPES[0]), cache_discovery=False)
    res = yt.videos().list(part="snippet,statistics", chart="mostPopular", regionCode=region, maxResults=limit).execute()
    return [{"title": i["snippet"]["title"], "channel": i["snippet"]["channelTitle"],
             "views": int(i.get("statistics", {}).get("viewCount", 0)), "tags": i["snippet"].get("tags", [])[:6],
             "url": f"https://www.youtube.com/watch?v={i['id']}"} for i in res.get("items", [])]


def drive_upload(path: Path, name: str, folder: str = "ReelCut") -> str:
    """Upload a file to Google Drive (inside a ReelCut folder) and return its link."""
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    drive = build("drive", "v3", credentials=credentials(EXTRA_SCOPES[1]), cache_discovery=False)
    q = f"name='{folder}' and mimeType='application/vnd.google-apps.folder' and trashed=false"
    found = drive.files().list(q=q, fields="files(id)").execute().get("files", [])
    fid = found[0]["id"] if found else drive.files().create(
        body={"name": folder, "mimeType": "application/vnd.google-apps.folder"}, fields="id").execute()["id"]
    f = drive.files().create(body={"name": name, "parents": [fid]}, media_body=MediaFileUpload(str(path), resumable=True),
                             fields="id,webViewLink").execute()
    return f.get("webViewLink") or f"https://drive.google.com/file/d/{f['id']}/view"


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
