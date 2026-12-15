"""More platforms, several accounts each, with your own tokens (official APIs only).

Accounts live in <storage>/accounts.json (on this computer only). Each platform needs:
- tiktok:   token (Content Posting API user token, scope video.publish). Unaudited TikTok apps can only post privately.
- linkedin: token (w_member_social) and author ("urn:li:person:..." or "urn:li:organization:...")
- x:        token (OAuth 2.0 user token with tweet.write and media.write; X may require a paid API plan)
- facebook: token (Page access token) and page_id
- threads:  token and user_id; needs REELCUT_PUBLIC_URL so Threads can fetch the clip
- bluesky:  handle and app_password (Settings > App passwords)
- pinterest: token (your own Pinterest app's user token with pins:write and boards:read) and board_id
  (Pinterest API v5; nothing is posted unless you add an account)
"""
from __future__ import annotations

import json
import math
import time
from pathlib import Path

import httpx

from app.core.config import settings

FIELDS = {
    "tiktok": ["token"], "linkedin": ["token", "author"], "x": ["token"], "facebook": ["token", "page_id"],
    "threads": ["token", "user_id"], "bluesky": ["handle", "app_password"], "pinterest": ["token", "board_id"],
}
CHUNK = 8 * 1024 * 1024


class SocialError(RuntimeError):
    pass


def client() -> httpx.Client:  # replaced in tests
    return httpx.Client(timeout=120)


# ---- accounts ----

def _file() -> Path:
    return settings.storage_dir / "accounts.json"


def _load() -> dict:
    f = _file()
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def accounts(platform: str | None = None):
    data = _load()
    if platform:
        return sorted(data.get(platform, {}))
    return {p: sorted(v) for p, v in data.items()}


def save_account(platform: str, name: str, fields: dict) -> None:
    if platform not in FIELDS:
        raise SocialError(f"Unknown platform {platform}")
    missing = [f for f in FIELDS[platform] if not str(fields.get(f, "")).strip()]
    if missing:
        raise SocialError(f"{platform} needs: {', '.join(missing)}")
    data = _load()
    data.setdefault(platform, {})[name.strip() or "main"] = {k: str(fields[k]).strip() for k in FIELDS[platform]}
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    _file().write_text(json.dumps(data, indent=2), encoding="utf-8")


def delete_account(platform: str, name: str) -> None:
    data = _load()
    data.get(platform, {}).pop(name, None)
    _file().write_text(json.dumps(data, indent=2), encoding="utf-8")


def account(platform: str, name: str | None) -> dict:
    accs = _load().get(platform, {})
    if not accs:
        raise SocialError(f"{platform.title()} is not connected yet")
    if name and name in accs:
        return accs[name]
    if name:
        raise SocialError(f"No {platform} account called {name}")
    return accs[sorted(accs)[0]]


def _ok(res: httpx.Response) -> dict:
    if res.status_code >= 400:
        raise SocialError(f"{res.request.url.host} said {res.status_code}: {res.text[:300]}")
    return res.json() if res.content and "json" in res.headers.get("content-type", "") else {}


# ---- platforms ----

def tiktok(path: Path, text: str, acc: dict) -> str:
    size = path.stat().st_size
    h = {"Authorization": f"Bearer {acc['token']}", "Content-Type": "application/json; charset=UTF-8"}
    with client() as c:
        init = _ok(c.post("https://open.tiktokapis.com/v2/post/publish/video/init/", headers=h, json={
            "post_info": {"title": text[:2200], "privacy_level": "SELF_ONLY"},
            "source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": size, "total_chunk_count": 1}}))
        data = init.get("data", {})
        _ok(c.put(data["upload_url"], content=path.read_bytes(),
                  headers={"Content-Type": "video/mp4", "Content-Range": f"bytes 0-{size - 1}/{size}"}))
    return f"tiktok:{data.get('publish_id', '')}"


def linkedin(path: Path, text: str, acc: dict) -> str:
    size = path.stat().st_size
    h = {"Authorization": f"Bearer {acc['token']}", "LinkedIn-Version": "202501", "X-Restli-Protocol-Version": "2.0.0"}
    with client() as c:
        init = _ok(c.post("https://api.linkedin.com/rest/videos?action=initializeUpload", headers=h, json={
            "initializeUploadRequest": {"owner": acc["author"], "fileSizeBytes": size, "uploadCaptions": False,
                                        "uploadThumbnail": False}}))["value"]
        etags, raw = [], path.read_bytes()
        for part in init["uploadInstructions"]:
            r = c.put(part["uploadUrl"], content=raw[part["firstByte"]: part["lastByte"] + 1])
            _ok(r)
            etags.append(r.headers.get("etag", ""))
        _ok(c.post("https://api.linkedin.com/rest/videos?action=finalizeUpload", headers=h, json={
            "finalizeUploadRequest": {"video": init["video"], "uploadToken": init.get("uploadToken", ""), "uploadedPartIds": etags}}))
        res = c.post("https://api.linkedin.com/rest/posts", headers=h, json={
            "author": acc["author"], "commentary": text[:3000], "visibility": "PUBLIC",
            "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
            "content": {"media": {"id": init["video"]}}, "lifecycleState": "PUBLISHED", "isReshareDisabledByAuthor": False})
        _ok(res)
    urn = res.headers.get("x-restli-id", "")
    return f"https://www.linkedin.com/feed/update/{urn}" if urn else "linkedin:posted"


def x(path: Path, text: str, acc: dict) -> str:
    h = {"Authorization": f"Bearer {acc['token']}"}
    raw, base = path.read_bytes(), "https://api.x.com/2/media/upload"
    with client() as c:
        mid = _ok(c.post(f"{base}/initialize", headers=h, json={"media_type": "video/mp4", "total_bytes": len(raw),
                                                                 "media_category": "tweet_video"}))["data"]["id"]
        for i in range(math.ceil(len(raw) / CHUNK)):
            _ok(c.post(f"{base}/{mid}/append", headers=h, data={"segment_index": str(i)},
                       files={"media": ("clip.mp4", raw[i * CHUNK:(i + 1) * CHUNK], "video/mp4")}))
        info = _ok(c.post(f"{base}/{mid}/finalize", headers=h)).get("data", {})
        for _ in range(60):
            state = (info.get("processing_info") or {}).get("state")
            if state in (None, "succeeded"):
                break
            if state == "failed":
                raise SocialError("X could not process the video")
            time.sleep((info.get("processing_info") or {}).get("check_after_secs", 2))
            info = _ok(c.get(base, headers=h, params={"command": "STATUS", "media_id": mid})).get("data", {})
        tweet = _ok(c.post("https://api.x.com/2/tweets", headers=h, json={"text": text[:280], "media": {"media_ids": [mid]}}))
    return f"https://x.com/i/status/{tweet['data']['id']}"


def facebook(path: Path, text: str, acc: dict) -> str:
    g, page = "https://graph.facebook.com/v21.0", acc["page_id"]
    with client() as c:
        start = _ok(c.post(f"{g}/{page}/video_reels", data={"upload_phase": "start", "access_token": acc["token"]}))
        vid, raw = start["video_id"], path.read_bytes()
        _ok(c.post(start.get("upload_url", f"https://rupload.facebook.com/video-upload/v21.0/{vid}"), content=raw,
                   headers={"Authorization": f"OAuth {acc['token']}", "offset": "0", "file_size": str(len(raw))}))
        _ok(c.post(f"{g}/{page}/video_reels", data={"upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
                                                     "description": text[:2200], "access_token": acc["token"]}))
    return f"https://www.facebook.com/reel/{vid}"


def threads(path: Path, text: str, acc: dict, public_video_url: str | None = None) -> str:
    if not public_video_url:
        raise SocialError("Threads needs REELCUT_PUBLIC_URL so it can fetch the clip")
    g = f"https://graph.threads.net/v1.0/{acc['user_id']}"
    with client() as c:
        box = _ok(c.post(f"{g}/threads", data={"media_type": "VIDEO", "video_url": public_video_url, "text": text[:500],
                                               "access_token": acc["token"]}))["id"]
        for _ in range(60):
            st = _ok(c.get(f"https://graph.threads.net/v1.0/{box}", params={"fields": "status", "access_token": acc["token"]}))
            if st.get("status") in ("FINISHED", None):
                break
            if st.get("status") == "ERROR":
                raise SocialError("Threads could not process the video")
            time.sleep(3)
        post = _ok(c.post(f"{g}/threads_publish", data={"creation_id": box, "access_token": acc["token"]}))
    return f"threads:{post.get('id', '')}"


def bluesky(path: Path, text: str, acc: dict) -> str:
    pds = "https://bsky.social"
    with client() as c:
        sess = _ok(c.post(f"{pds}/xrpc/com.atproto.server.createSession",
                          json={"identifier": acc["handle"], "password": acc["app_password"]}))
        auth = {"Authorization": f"Bearer {sess['accessJwt']}"}
        host = (sess.get("didDoc", {}).get("service", [{}])[0].get("serviceEndpoint") or pds).split("//")[-1]
        svc = _ok(c.get(f"{pds}/xrpc/com.atproto.server.getServiceAuth", headers=auth, params={
            "aud": f"did:web:{host}", "lxm": "com.atproto.repo.uploadBlob", "exp": int(time.time()) + 1800}))["token"]
        job = _ok(c.post("https://video.bsky.app/xrpc/app.bsky.video.uploadVideo", params={"did": sess["did"], "name": path.name},
                         content=path.read_bytes(), headers={"Authorization": f"Bearer {svc}", "Content-Type": "video/mp4"}))
        status = job.get("jobStatus", job)
        for _ in range(90):
            if status.get("blob") or status.get("state") == "JOB_STATE_COMPLETED":
                break
            if status.get("state") == "JOB_STATE_FAILED":
                raise SocialError("Bluesky could not process the video")
            time.sleep(2)
            status = _ok(c.get("https://video.bsky.app/xrpc/app.bsky.video.getJobStatus", headers=auth,
                               params={"jobId": status["jobId"]}))["jobStatus"]
        rec = _ok(c.post(f"{pds}/xrpc/com.atproto.repo.createRecord", headers=auth, json={
            "repo": sess["did"], "collection": "app.bsky.feed.post",
            "record": {"$type": "app.bsky.feed.post", "text": text[:300], "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                       "embed": {"$type": "app.bsky.embed.video", "video": status["blob"]}}}))
    return f"https://bsky.app/profile/{acc['handle']}/post/{rec['uri'].rsplit('/', 1)[-1]}"


def pinterest(path: Path, text: str, acc: dict, poll: float = 3) -> str:
    """Video Pin: register media, upload to Pinterest's S3 form, wait, then create the Pin on the board."""
    api, h = "https://api.pinterest.com/v5", {"Authorization": f"Bearer {acc['token']}"}
    title, _, rest = text.partition("\n")
    with client() as c:
        media = _ok(c.post(f"{api}/media", headers=h, json={"media_type": "video"}))
        _ok(c.post(media["upload_url"], data=media.get("upload_parameters", {}),
                   files={"file": (path.name, path.read_bytes(), "video/mp4")}))
        for _ in range(100):
            status = _ok(c.get(f"{api}/media/{media['media_id']}", headers=h)).get("status")
            if status == "succeeded":
                break
            if status == "failed":
                raise SocialError("Pinterest could not process the video")
            time.sleep(poll)
        else:
            raise SocialError("Pinterest is still processing the video. Try again in a few minutes.")
        pin = _ok(c.post(f"{api}/pins", headers=h, json={
            "board_id": acc["board_id"], "title": title.strip()[:100], "description": (rest.strip() or title)[:500],
            "media_source": {"source_type": "video_id", "media_id": media["media_id"],
                             "cover_image_key_frame_time": 1}}))
    return f"https://www.pinterest.com/pin/{pin['id']}/"


POSTERS = {"tiktok": tiktok, "linkedin": linkedin, "x": x, "facebook": facebook, "threads": threads, "bluesky": bluesky,
           "pinterest": pinterest}


def post(platform: str, path: Path, text: str, account_name: str | None = None, public_video_url: str | None = None) -> str:
    acc = account(platform, account_name)
    if platform == "threads":
        return threads(path, text, acc, public_video_url)
    return POSTERS[platform](path, text, acc)
