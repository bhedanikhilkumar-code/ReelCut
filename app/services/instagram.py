"""Publish clips as Instagram Reels with the Instagram Graph API.

Two kinds of access token are supported:

* **Facebook Login token** (recommended, from Graph API Explorer or your Meta app).
  Works with an Instagram Business/Creator account linked to a Facebook Page.
  The video is sent straight from this computer (resumable upload via
  ``rupload.facebook.com``), so nothing has to be online.
* **Instagram Login token** (starts with ``IG``). Meta only accepts a public
  ``video_url`` for these, so set ``REELCUT_PUBLIC_URL`` to an address where this
  ReelCut server is reachable from the internet.

Several accounts (Pro F4): the first one is "main" (``<storage>/instagram.json``); more accounts are
saved under a name you pick in ``<storage>/instagram_accounts/<name>.json``.

Flow: create a REELS container → upload / let Meta fetch the video → wait until the
container is ``FINISHED`` → ``media_publish`` → read the permalink.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from app.core.config import settings

GRAPH_VERSION = "v27.0"
FB_GRAPH = f"https://graph.facebook.com/{GRAPH_VERSION}"
IG_GRAPH = f"https://graph.instagram.com/{GRAPH_VERSION}"
CAPTION_LIMIT = 2200
HASHTAG_LIMIT = 30


class InstagramError(RuntimeError):
    pass


@dataclass
class Account:
    token: str
    ig_user_id: str
    username: str
    mode: str  # "facebook" or "instagram"

    @property
    def graph(self) -> str:
        return FB_GRAPH if self.mode == "facebook" else IG_GRAPH


MAIN = "main"


def account_slug(name: str | None) -> str:
    """File-safe account name; empty or "main" means the main account."""
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", (name or "").strip())[:40].strip("_")
    return slug if slug and slug.lower() != MAIN else MAIN


def _extra_dir() -> Path:
    return settings.storage_dir / "instagram_accounts"


def account_path(name: str | None = None) -> Path:
    slug = account_slug(name)
    if slug == MAIN:
        return settings.storage_dir / "instagram.json"
    return _extra_dir() / f"{slug}.json"


def load_account(name: str | None = None) -> Account | None:
    try:
        return Account(**json.loads(account_path(name).read_text(encoding="utf-8")))
    except (FileNotFoundError, ValueError, TypeError):
        return None


def accounts() -> list[str]:
    """Connected account names: "main" first, then the extra ones."""
    names = [MAIN] if account_path().exists() else []
    if _extra_dir().is_dir():
        names += sorted(f.stem for f in _extra_dir().glob("*.json"))
    return names


def disconnect(name: str | None = None) -> None:
    account_path(name).unlink(missing_ok=True)


def _check(res: httpx.Response) -> dict:
    try:
        data = res.json()
    except ValueError:
        data = {}
    if res.status_code >= 400 or "error" in data:
        msg = (data.get("error") or {}).get("message") or res.text[:200]
        raise InstagramError(f"Instagram said: {msg}")
    return data


def exchange_long_lived(token: str, app_id: str, app_secret: str, http: httpx.Client) -> str:
    """Swap a 1-hour Facebook token for a ~60-day one."""
    data = _check(http.get(f"{FB_GRAPH}/oauth/access_token", params={
        "grant_type": "fb_exchange_token", "client_id": app_id,
        "client_secret": app_secret, "fb_exchange_token": token,
    }))
    return data["access_token"]


def connect(token: str, app_id: str | None = None, app_secret: str | None = None,
            http: httpx.Client | None = None, name: str | None = None) -> Account:
    """Find the Instagram professional account behind ``token`` and save it."""
    token = token.strip()
    if not token:
        raise InstagramError("Paste an access token first.")
    http = http or httpx.Client(timeout=30)
    if token.startswith("IG"):
        me = _check(http.get(f"{IG_GRAPH}/me", params={"fields": "user_id,username", "access_token": token}))
        acc = Account(token, str(me.get("user_id") or me["id"]), me.get("username", ""), "instagram")
    else:
        if app_id and app_secret:
            token = exchange_long_lived(token, app_id, app_secret, http)
        pages = _check(http.get(f"{FB_GRAPH}/me/accounts", params={
            "fields": "name,instagram_business_account{id,username}", "access_token": token,
        })).get("data", [])
        linked = [p["instagram_business_account"] for p in pages if p.get("instagram_business_account")]
        if not linked:
            raise InstagramError(
                "No Instagram Business/Creator account found. Switch Instagram to a professional account, "
                "link it to a Facebook Page, and include instagram_basic, instagram_content_publish and "
                "pages_show_list when you create the token."
            )
        ig = linked[0]
        acc = Account(token, ig["id"], ig.get("username", ""), "facebook")
    path = account_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(acc.__dict__), encoding="utf-8")
    return acc


def build_caption(title: str, description: str, hashtags: list[str]) -> str:
    tags = []
    for h in hashtags:
        h = h.strip()
        if h and h.lower() not in ("#shorts",):
            tags.append(h if h.startswith("#") else "#" + h)
    tags = tags[:HASHTAG_LIMIT]
    parts = [p.strip() for p in (title, description) if p and p.strip()]
    body = "\n\n".join(parts)
    tag_line = " ".join(tags)
    room = CAPTION_LIMIT - len(tag_line) - 2
    if len(body) > room:
        body = body[: max(room - 1, 0)].rstrip() + "…"
    return (body + "\n\n" + tag_line).strip()


def _wait_finished(acc: Account, container: str, http: httpx.Client, timeout: float, poll: float) -> None:
    deadline = time.monotonic() + timeout
    while True:
        data = _check(http.get(f"{acc.graph}/{container}", params={
            "fields": "status_code,status", "access_token": acc.token,
        }))
        code = data.get("status_code")
        if code in ("FINISHED", "PUBLISHED"):
            return
        if code in ("ERROR", "EXPIRED"):
            raise InstagramError(f"Instagram could not process the video: {data.get('status', code)}")
        if time.monotonic() > deadline:
            raise InstagramError("Instagram is still processing the video. Try publishing again in a few minutes.")
        time.sleep(poll)


def publish_reel(
    video: Path, caption: str, share_to_feed: bool = True, public_url: str | None = None,
    http: httpx.Client | None = None, timeout: float = 300, poll: float = 3, account: str | None = None,
) -> str:
    """Upload ``video`` as a Reel and return its permalink."""
    acc = load_account(account)
    if acc is None:
        if account_slug(account) != MAIN:
            raise InstagramError(f"No Instagram account called {account}")
        raise InstagramError("Instagram is not connected yet.")
    if not video.exists():
        raise InstagramError(f"Clip not found: {video}")
    http = http or httpx.Client(timeout=httpx.Timeout(30, write=600))
    params = {"media_type": "REELS", "caption": caption, "share_to_feed": str(share_to_feed).lower(),
              "access_token": acc.token}

    if acc.mode == "facebook":
        created = _check(http.post(f"{acc.graph}/{acc.ig_user_id}/media", params={**params, "upload_type": "resumable"}))
        container = created["id"]
        uri = created.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{GRAPH_VERSION}/{container}"
        if not uri.startswith("http"):
            uri = "https://" + uri
        _check(http.post(uri, content=video.read_bytes(), headers={
            "Authorization": f"OAuth {acc.token}", "offset": "0", "file_size": str(video.stat().st_size),
        }))
    else:
        if not public_url:
            raise InstagramError(
                "Instagram Login tokens need the clip at a public link. Set REELCUT_PUBLIC_URL, "
                "or connect with a Facebook Login token instead (no public link needed)."
            )
        created = _check(http.post(f"{acc.graph}/{acc.ig_user_id}/media", params={**params, "video_url": public_url}))
        container = created["id"]

    _wait_finished(acc, container, http, timeout, poll)
    media = _check(http.post(f"{acc.graph}/{acc.ig_user_id}/media_publish",
                             params={"creation_id": container, "access_token": acc.token}))
    info = _check(http.get(f"{acc.graph}/{media['id']}", params={"fields": "permalink", "access_token": acc.token}))
    return info.get("permalink") or f"https://www.instagram.com/{acc.username}/"
