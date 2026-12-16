# Changelog

All notable changes to ReelCut. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.8.0] - 2026-12-16

**Python 3.12 or newer is now required.** Python 3.10 and 3.11 are no longer supported; the Windows installer
bundles Python 3.12 as before.

### Security
- Job ids from the URL are validated, so `/jobs/%2e%2e` can no longer read files outside the storage folder.
- Upload size limits (`REELCUT_MAX_UPLOAD_MB`, `REELCUT_MAX_ASSET_MB`), a 2048-character cap on links and caps on option lists.
- Tokens, API keys and passwords are scrubbed from job errors, API error messages and logs.
- Share and embed pages escape the host and token taken from the request.
- `SECURITY.md`, `pip-audit` in CI and Dependabot.

### Changed
- Accessibility: a "Skip to main content" link, arrow-key navigation between the Style / Settings / Pro tabs,
  keyboard focus kept inside the Accounts panel while it is open, a visible focus ring on the language picker,
  screen-reader labels in Hindi and Gujarati too, and error messages that are read out. Grey and orange text is a
  little darker so it meets WCAG AA contrast; a few controls no longer stick out of their boxes by a few pixels.
- Uploaded .mov / .mkv files are rewrapped as MP4 without re-encoding when their codecs allow, so long uploads
  start much sooner and every clip is encoded only once; other files are still converted as before.
- Jobs started together share one Whisper model load instead of loading it twice.
- Accounts panel: Tab and Shift+Tab now wrap inside it and never reach the page behind; Escape closes it and puts
  focus back on whatever opened it (the Accounts button, the connect banner or a post button).
- **Python 3.12 or newer is now required** (3.10 and 3.11 are no longer supported). `start.sh` / `start.bat` say
  so when an older Python is found; the Windows installer already bundles Python 3.12.
- Minimum versions raised: faster-whisper 1.2.1, httpx 0.29, OpenCV 4.14, Google API client
  2.204.1, google-auth-oauthlib 1.5, FastAPI 0.168, Uvicorn 0.56, pydantic-settings 2.16.4, yt-dlp 2026.12.12,
  python-multipart 0.0.34, Pillow 13 and NumPy 2.5.5; extras argostranslate 1.11 and piper-tts 1.9.1.
- `REELCUT_MAX_JOBS` caps how many jobs analyse or render at the same time (off by default).

### Fixed
- FFmpeg, ffprobe and Piper runs have timeouts and say plainly when a tool is missing or fails.
- yt-dlp downloads and channel checks give up on a dead connection instead of hanging.
- Failed jobs clean up half-downloaded files and always show an error.
- Jobs that were running when ReelCut was closed are marked failed on the next start instead of spinning forever.
- A Whisper model that cannot be downloaded or loaded now explains why.

### Added
- `/health` also reports ffprobe, whether storage is writable, `ready` and a list of problems.
- Structured logging with the job id on every line (`REELCUT_LOG_LEVEL`, `REELCUT_LOG_FORMAT=json`).
- Several YouTube channels and Instagram accounts: connect extra ones under a name and pick the account when
  you schedule a clip or post through the API (`?account=NAME`). The first one stays the main account.
- Pinterest video Pins with your own Pinterest app token and a board ID (Accounts → More platforms).
- Find moments by what is on screen: "Action on screen" (motion and scene changes) and "Faces on camera",
  using quick FFmpeg + OpenCV checks (about 2 seconds per minute of video, no downloads).
- Reddit post to reel: a public Reddit post becomes a short script shown as captions over your own background
  video, read aloud with Piper when it is installed (Pro → Clipping).

### Developer
- CI: ruff lint, pytest with coverage on Python 3.12 and 3.13 (Ubuntu) and Windows, pip cache.
- `pyproject.toml` (ruff, pytest, coverage, mypy config), `requirements-dev.txt`, `.editorconfig`,
  issue / PR templates, `CODE_OF_CONDUCT.md`, this changelog, mypy over the whole `app` package.
- Test suite grown from 186 to 308 tests.
- End-to-end smoke test: a synthetic FFmpeg video (testsrc + sine) runs through the real pipeline with Whisper
  mocked, and ffprobe checks the vertical 1080x1920 H.264/AAC output and its length.
- GitHub Actions bumped to actions/checkout v7, actions/setup-python v7, actions/upload-artifact v7 and
  softprops/action-gh-release v3;
  pytest 9.2 and pytest-cov 7.1 for development.
- `docs/PIPELINE.md` parity table brought up to date with `docs/PRO-PLAN.md`.

## [0.7.0] - 2026-12-14

### Added
- Hinglish and Gujlish captions written in Roman letters.
- Pro features, all free and off by default:
  - Editing: cut silences, filler words and bad takes; text-based trimming; auto zoom; clean audio; fades;
    progress bar; sound effects; B-roll from Pexels or AI images; ask to edit in plain words; one-switch auto edit;
    sharper upscale; optional Piper AI voiceover.
  - Captions: censor, custom vocabulary, colours, animations, your own font, auto emoji, key-word highlight,
    text overlays, caption translation.
  - Brand: media library, logo, presets and brand kits, intro / outro cards, media overlays, custom emojis.
  - Reframe: split screen with gameplay video, Square Frame layout, manual framing, speaker and motion tracking.
  - Clipping: viral score breakdown, clip types, prompt-to-clip, energy and emotion signals, find other clips,
    clip duration presets, 99 spoken languages, more import sites.
  - Export: 16:9, 2K / 4K and 60 fps, thumbnails, per-platform posts, ZIP download, EDL and FCPXML,
    rename projects and clips, collections.
  - Publishing: TikTok, LinkedIn, X, Facebook Page, Threads and Bluesky with several accounts each; local post
    scheduler; auto-clip new channel uploads; YouTube views and trending; Save to Google Drive.
  - Integrations: API key and team sign-in, webhooks (Zapier / Make / n8n), share pages with embed code,
    MCP server for Claude, ChatGPT and Cursor; video ideas and a teleprompter.

## [0.6.1] - 2026-12-10

### Fixed
- Fonts and SVG icons are served with the right MIME types on Windows, so the web UI looks right there.

## [0.6.0] - 2026-12-10

### Added
- Editor-style web UI with live preview, bundled fonts and a real preview frame, iOS-style Liquid Glass look.
- English / Hindi / Gujarati language switch in the UI.
- Five new caption style presets and a new logo mark.

[Unreleased]: https://github.com/bhedanikhilkumar-code/ReelCut/compare/v0.8.0...HEAD
[0.8.0]: https://github.com/bhedanikhilkumar-code/ReelCut/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/bhedanikhilkumar-code/ReelCut/compare/v0.6.1...v0.7.0
[0.6.1]: https://github.com/bhedanikhilkumar-code/ReelCut/compare/v0.6.0...v0.6.1
[0.6.0]: https://github.com/bhedanikhilkumar-code/ReelCut/compare/v0.5.0...v0.6.0
