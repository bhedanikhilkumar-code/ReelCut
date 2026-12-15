# ReelCut API (free, local)

ReelCut is a FastAPI server. Everything the web page does is an HTTP call you can make yourself.
Interactive docs: `http://127.0.0.1:8000/docs` while ReelCut runs.

## Access
- From the same computer nothing is needed.
- From other devices or apps set `REELCUT_API_KEY=...` and send `X-API-Key: <key>` (or `Authorization: Bearer <key>`).
- Teammates on your network: `REELCUT_USERS="asha:pass1,ravi:pass2"`; the browser asks for a name and password.
- Share pages (`/share/...`) and `/health` are always open.

## Main calls
| Call | What it does |
|---|---|
| `POST /jobs` `{url, ...options}` | Clip a link (YouTube, Vimeo, Twitch, Loom, a direct .mp4 ...) |
| `POST /jobs/upload` (multipart `file`, `options` JSON) | Clip a file (413 above `REELCUT_MAX_UPLOAD_MB`) |
| `GET /health` | `status`, `version`, `ffmpeg`, `ffprobe`, `storage_writable`, `ready` and a list of `problems` |
| `POST /jobs/playlist` | One job per playlist video |
| `GET /jobs/{id}` | Progress, clips, viral scores, posts |
| `POST /jobs/{id}/reselect` `{clip_prompt, clip_type, clips}` | Find other clips on the same transcript |
| `POST /jobs/{id}/render` `{clips:[{start,end,title,cuts,crop_x}]}` | Render (edited) clips |
| `PATCH /jobs/{id}` `{title, collection, clip_titles}` | Rename, file in a collection |
| `GET /jobs/{id}/zip` · `/export.edl` · `/export.fcpxml` · `/transcript` | Downloads |
| `GET /jobs/{id}/clips/{n}/video` · `/srt` · `/thumb` | One clip's files |
| `POST /jobs/{id}/clips/{n}/share` | Share page with download and embed code |
| `POST /jobs/{id}/clips/{n}/publish` · `/instagram` | Post now (main account) |
| `POST /jobs/{id}/clips/{n}/post/{platform}?account=NAME` | Post now with a named account (any platform) |
| `GET /accounts` · `GET/POST /accounts/{platform}` · `DELETE /accounts/{platform}/{name}` | Named accounts (never the tokens). YouTube channels are added with `GET /youtube/connect?account=NAME` |
| `POST /reddit/reel` `{url, background, voice, max_words, caption_style}` | Reddit post → reel over a media-library video (job with one clip) |
| `GET/POST /music`, `/fonts`, `/media`; `GET/PUT/DELETE /presets/{name}` | Libraries and presets |

All options are listed under `JobOptions` in `/docs`; every Pro option is off unless you send it.

## Webhooks (Zapier, Make, n8n)
Set `webhook_url` on a job, or `REELCUT_WEBHOOK_URL` for all jobs. ReelCut POSTs JSON when a job is
ready for review, done or failed: `{event, job_id, title, status, error, collection, clips:[{title, description, hashtags,
start, end, viral, posts, video_url}]}`. `video_url` is absolute when `REELCUT_PUBLIC_URL` is set.
