# Contributing to ReelCut

Thanks for helping! This file is for developers. If you just want to make Shorts, read the [README](README.md).

## How it works
Download (yt-dlp) → transcribe (faster-whisper, word timestamps) → pick highlights (heuristic + audio energy, optional LLM) → find faces (OpenCV) → render (FFmpeg: crop/card layout, captions, music) → title, description, hashtags → optional YouTube upload.

Full design and the feature-parity table with other open-source clippers: [docs/PIPELINE.md](docs/PIPELINE.md).

## Project layout
```
app/
  main.py              FastAPI app factory, serves the web UI at /
  cli.py               command line (python -m app.cli)
  pipeline.py          runs a job end to end
  api/jobs.py          /jobs, /jobs/playlist, /jobs/upload, /music routes
  core/                config (env vars), models, job store
  services/            downloader, transcriber, selector, audio, faces,
                       captions, renderer, llm, ai_picker, metadata, publisher
  static/index.html    the web UI (plain HTML + JS, no build step)
tests/                 pytest suite
docs/PIPELINE.md       architecture notes
```

## Dev setup
Needs Python 3.10+ and FFmpeg on your `PATH`.
```bash
git clone https://github.com/bhedanikhilkumar-code/ReelCut.git && cd ReelCut
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```
Interactive API docs: http://localhost:8000/docs

## Tests
```bash
ruff check app tests          # lint (config in pyproject.toml)
mypy                          # types for the whole app package (config in pyproject.toml)
pytest -q --cov=app           # tests with a coverage report
```
All tests and the lint must pass before you push. CI (GitHub Actions, `.github/workflows/ci.yml`) runs ruff, then pytest on Python 3.10, 3.11 and 3.12 (Ubuntu, with coverage) and on Windows (Python 3.12, the same subset the installer build runs) for every push and PR. Tests never hit the network: downloads, Whisper, LLM and YouTube calls are mocked.

`tests/test_e2e_smoke.py` is the end-to-end check: it makes a 30-second synthetic video with FFmpeg
(`testsrc` + a sine tone), runs the real pipeline with Whisper mocked, and checks the 1080x1920 MP4 with ffprobe.
It needs `ffmpeg` and `ffprobe` on PATH and skips itself otherwise: `pytest -q tests/test_e2e_smoke.py`.

### Web UI check (accessibility and layout)
`tests/test_ui_i18n.py` makes sure every UI text and accessible label exists in English, Hindi and Gujarati.
For layout, run the headless check after UI changes (it is not part of CI):
```bash
pip install playwright && python -m playwright install chromium   # once
python scripts/ui_check.py --out ui-shots
```
It opens Choose style, Settings, Pro (all groups) and Accounts in EN / HI / GU, light and dark, desktop and phone
sizes, saves full-page screenshots and fails on fields without labels, unnamed buttons, images without alt text,
text below WCAG AA contrast, sideways overflow and words broken across lines. Install a Devanagari / Gujarati font
(for example `fonts-noto-core` on Linux) so Hindi and Gujarati render like on users' machines.

UI conventions: every new text goes into `UI` with all three languages; static `aria-label`s carry
`data-i18n-aria="key"`; link-coloured text uses `--accent-text` (the bright `--accent` is for fills and focus rings).

## CLI
```bash
python -m app.cli "https://youtu.be/VIDEO_ID" -n 3 -l hi -a 9:16 -c karaoke -o out/
python -m app.cli talk.mp4 --layout card --captions boxed --music lofi.mp3
python -m app.cli "https://www.youtube.com/playlist?list=PL..." --max-videos 5
python -m app.cli auth-youtube --client-secrets client_secret.json
python -m app.cli talk.mp4 --publish private
```
Run `python -m app.cli -h` for every flag.

## API
| Method | Path | What it does |
|---|---|---|
| GET | `/jobs?limit=10` | Recent jobs, newest first (web UI "Recent") |
| POST | `/jobs` | Start from a YouTube link: `{"url": "...", "clips": 3, "language": "hi"}` |
| POST | `/jobs/upload` | Multipart `file` + `options` (JSON) |
| POST | `/jobs/playlist` | One job per video: `{"url": "...list=...", "max_videos": 5}` |
| GET | `/jobs/{id}` | Status, progress, suggested clips |
| POST | `/jobs/{id}/render` | Render suggested clips, or send edited `clips: [{start, end, title}]` |
| GET | `/jobs/{id}/clips/{n}/video` | Download MP4 |
| GET | `/jobs/{id}/clips/{n}/srt` | Download subtitles |
| POST / GET | `/music` | Upload a music track / list tracks; pass `"music": "name.mp3"` in job options |
| POST | `/jobs/{id}/clips/{n}/publish` | Upload a clip to YouTube Shorts: `{"privacy": "private"}` |
| GET | `/youtube/status` | `{connected, has_client}` |
| POST | `/youtube/client` | Upload the OAuth client JSON (Desktop app) |
| GET | `/youtube/connect` → `/youtube/callback` | Google sign-in (loopback redirect to 127.0.0.1, PKCE) |
| POST | `/youtube/disconnect` | Remove the saved token |
| GET | `/instagram/status` | `{connected, username, mode}` |
| POST | `/instagram/connect` | `{token, app_id?, app_secret?}`; finds the linked IG professional account |
| POST | `/instagram/disconnect` | Forget the token |
| POST | `/jobs/{id}/clips/{n}/instagram` | Publish a clip as a Reel: `{"share_to_feed": true}` |
| GET | `/health` | Health + FFmpeg check |

## Configuration
Environment variables (or a `.env` file):

| Variable | Default | Notes |
|---|---|---|
| `REELCUT_STORAGE_DIR` | `storage` | Where jobs, clips, music and the YouTube token live |
| `REELCUT_WHISPER_MODEL` | `small` | `tiny`, `base`, `small`, `medium`, `large-v3` |
| `REELCUT_DEFAULT_LANGUAGE` | `hi` | `hi`, `gu`, `en` or `auto` |
| `REELCUT_LLM_BASE_URL` | – | e.g. `http://localhost:11434/v1` for Ollama |
| `REELCUT_LLM_API_KEY` | – | Needed for hosted APIs |
| `REELCUT_LLM_MODEL` | `qwen2.5:7b` | Any chat model |
| `REELCUT_PUBLIC_URL` | – | Only for Instagram Login tokens: public address of this server so Meta can fetch clips |

## Web UI notes
`app/static/index.html` is a single dependency-free page (no build step). Light editor-style layout: settings and caption-style grid on the left, live CSS preview of the chosen style on the right. Site text is translated through the `UI` table (`data-i18n` / `data-i18n-ph` attributes, `t(key)` in JS) in English (default), Hindi and Gujarati; the choice is kept in `rc-lang`. To add a string, add a row to `UI` with all three languages. Caption presets live in `app/services/captions.py` (`_STYLES`); the tiles' CSS classes `cap-<style>` mirror them. Settings are kept in `localStorage` (`rc-settings`), theme in `rc-theme` (light by default). Accounts live in a slide-over drawer; publish actions use a `<dialog>` confirm and toasts. `tests/test_recent_jobs.py` guards that the account loaders run at boot.

## Instagram publishing notes
`app/services/instagram.py` follows Meta's Content Publishing flow: REELS container → upload → poll `status_code` → `media_publish` → permalink.
Facebook Login tokens (graph.facebook.com) can send local files with the resumable upload on `rupload.facebook.com`. Instagram Login tokens (graph.instagram.com, start with `IG`) cannot, so they need `REELCUT_PUBLIC_URL`. Tests use `httpx.MockTransport`; no real Meta calls.

## Windows installer
`.github/workflows/release.yml` builds `ReelCut-Setup-<version>.exe` on `windows-latest`:
PyInstaller (`packaging/reelcut.spec`, entry `packaging/launcher.py` → `app/desktop.py`) bundles Python, dependencies, the web UI and FFmpeg, then Inno Setup (`packaging/installer.iss`) wraps it. The packaged app is smoke-tested with `ReelCut.exe --check`.

- Every run uploads the installer as a workflow artifact (run it manually from the Actions tab).
- Pushing a tag like `v0.2.0` also publishes a GitHub Release with the installer attached.
- Try the launcher locally with `python -m app.desktop` (`--check` to verify an install).

## Commit and PR rules
- One logical change per commit, using [Conventional Commits](https://www.conventionalcommits.org/): `feat:`, `fix:`, `docs:`, `test:`, `ci:`, `build:`, `refactor:`, with a short body saying what and why.
- Add or update tests with every feature or fix.
- Keep user-facing docs in `README.md` simple (no code); put developer details here.
- Open PRs as drafts until CI is green.

## Roadmap
Done: YouTube / playlist / file input, Whisper captions (Hindi, Gujarati, English), heuristic + audio + LLM highlight picking, face-tracked crop and card layout, 9:16 / 4:5 / 1:1, caption styles, hook title, SRT, auto metadata, review step, jobs API, web UI, CLI, Docker, music bed with auto-ducking, YouTube Shorts publish, Windows installer, Instagram Reels publish.

Ideas (PRs welcome):
- [ ] Hosted demo / one-click deploy
- [ ] B-roll and emoji overlays
- [ ] Speaker diarization for podcasts

## License
By contributing you agree your code is released under the MIT License.


## Pro features (developer notes)

Plan and status of every Pro feature: [docs/PRO-PLAN.md](docs/PRO-PLAN.md). API: [docs/API.md](docs/API.md). MCP: [docs/MCP.md](docs/MCP.md).

- Every Pro option is a `JobOptions` field that defaults to off; `Fx()` with no arguments renders exactly as before.
- Render order per clip: cut plan (`services/editing.py`, `services/pro.plan_clip`) → framing (`face_tracker.track`,
  layouts card / crop / split / square) → zoom → overlays (B-roll, media, emoji, logo, progress bar) → captions
  (`captions.build_ass` + `pro.caption_extras`) → audio (bleeps, clean audio, SFX, music) → fades → intro/outro
  (`pro.add_cards`) → encode. All of it is one FFmpeg graph built by `renderer.build_command`.
- New modules: `editing`, `pro`, `sfx`, `censor`, `vocab`, `fonts`, `emoji`, `media`, `cards`, `translate`,
  `thumbnail`, `exporters`, `access`, `webhooks`, `sharing`, `posting`, `scheduler`, `watcher`, `background`,
  `social`, `broll`, `chat_edit`, `voice`, plus `app/mcp_server.py`.
- The Pro tab is generated from the `PRO_SPEC` list in `app/static/index.html`; add an entry and its strings
  (English, Hindi, Gujarati) to `UI`.
- Optional heavy extras live in `requirements-extra.txt` and are imported lazily with a clear message when missing.
- Cloud features use the user's own keys (env `REELCUT_PEXELS_KEY`, `REELCUT_IMAGE_*`, `REELCUT_API_KEY`,
  `REELCUT_USERS`, `REELCUT_WEBHOOK_URL`, `REELCUT_PIPER_MODEL`, or the UI). Tests mock every external API.

## Repository conventions
- Lint and test config: `pyproject.toml`; editor settings: `.editorconfig`.
- Commits follow [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `test:`, `ci:` ...) with a short body saying why.
- Add a line to `CHANGELOG.md` under "Unreleased" for anything users or developers would notice.
- Security issues: see [SECURITY.md](SECURITY.md). Behaviour: [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
- The hardening checklist (CI, security, robustness) lives in [docs/HARDENING.md](docs/HARDENING.md).

## Runtime settings for operators
All optional, as environment variables or in a `.env` file:

| Variable | Default | What it does |
|---|---|---|
| `REELCUT_MAX_UPLOAD_MB` | `20480` | Largest video upload (413 above it; 0 = no limit) |
| `REELCUT_MAX_ASSET_MB` | `1024` | Largest music / font / media library file |
| `REELCUT_FFMPEG_TIMEOUT` | `7200` | Seconds one FFmpeg run may take |
| `REELCUT_PROBE_TIMEOUT` | `60` | Seconds for ffprobe checks |
| `REELCUT_DOWNLOAD_SOCKET_TIMEOUT` | `60` | yt-dlp gives up on a silent connection after this |
| `REELCUT_MAX_JOBS` | `0` | Jobs that analyse / render at the same time; the rest wait with "Waiting for another job to finish" (0 = no cap) |
| `REELCUT_LOG_LEVEL` | `WARNING` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `REELCUT_LOG_FORMAT` | `text` | `json` for one JSON object per line |
