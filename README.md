# ReelCut ✂️🎬

Turn long YouTube videos into vertical **Shorts / Reels** with auto-generated
**Hindi / Gujarati / English captions**.

> Paste a YouTube link → ReelCut finds the best moments → you get 9:16 clips with burned-in subtitles.

## Stack
- **FastAPI** – backend API
- **yt-dlp** – video download
- **Whisper (faster-whisper)** – speech-to-text in Hindi, Gujarati, English
- **FFmpeg** – cutting, 9:16 cropping, subtitle burn-in

## Roadmap
- [x] Project setup
- [x] FastAPI skeleton + health check
- [x] YouTube download service (yt-dlp)
- [x] Transcription service (Whisper)
- [x] Highlight / clip selection (heuristic scorer)
- [x] Vertical render + captions (FFmpeg)
- [x] Local file upload (MP4 / MOV / MKV / WEBM) besides YouTube links
- [x] Audio-energy scoring + optional LLM highlight picker (Ollama / OpenAI-compatible / Gemini) with heuristic fallback
- [x] Face-tracked smart crop (auto), plus blurred "card" layout
- [x] Aspect ratios: 9:16, 4:5, 1:1
- [x] Caption styles (karaoke, boxed, minimal), position, font size
- [x] Hook title overlay on each clip
- [x] SRT export per clip
- [x] Auto title, description and hashtags per clip
- [x] Review shortlist / manual timestamps before render
- [x] Jobs API with live progress (submit, poll, download)
- [x] Web UI: paste link or upload, previews, one-click downloads
- [x] CLI (`python -m app.cli <url-or-file>`)
- [x] Docker + deployment
- [x] Playlist input (API + CLI)
- [x] Background music bed with auto-ducking
- [x] Auto-publish to YouTube Shorts

## Features
- YouTube link, **playlist**, or file upload (MP4, MOV, MKV, WEBM)
- Whisper transcription with word timestamps: Hindi, Gujarati, English or auto
- Smart highlight picking: hook words (EN/HI/GU), questions, numbers, speech pace, audio energy
- Optional AI picker (Ollama / OpenAI / Groq / Gemini, any OpenAI-compatible API) with automatic fallback
- Face-tracked crop, or blurred-background card layout
- 9:16, 4:5 and 1:1 output
- Word-by-word captions: karaoke, boxed or minimal; bottom, middle or top
- Hook title overlay, SRT export, auto title + description + hashtags
- Background music that loops and ducks automatically when someone speaks
- Review step: edit start/end and titles before rendering
- One-click publish to YouTube Shorts (private, unlisted or public)
- Web UI, REST API, CLI, Docker

## Quick start
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```
Open http://localhost:8000, paste a YouTube link, and hit **Make Shorts**.
FFmpeg must be installed and on your `PATH`.

### Docker
```bash
docker compose up --build
```

### CLI
```bash
python -m app.cli "https://youtu.be/VIDEO_ID" -n 3 -l hi -a 9:16 -c karaoke -o out/
python -m app.cli talk.mp4 --layout card --captions boxed
```

## API
| Method | Path | What it does |
|---|---|---|
| POST | `/jobs` | Start from a YouTube link: `{"url": "...", "clips": 3, "language": "hi"}` |
| POST | `/jobs/upload` | Multipart `file` + `options` (JSON) |
| POST | `/jobs/playlist` | One job per video: `{"url": "...list=...", "max_videos": 5}` |
| GET | `/jobs/{id}` | Status, progress, suggested clips |
| POST | `/jobs/{id}/render` | Render suggested clips, or send edited `clips: [{start, end, title}]` |
| GET | `/jobs/{id}/clips/{n}/video` | Download MP4 |
| GET | `/jobs/{id}/clips/{n}/srt` | Download subtitles |
| POST / GET | `/music` | Upload a music track / list tracks, then pass `"music": "name.mp3"` in job options |
| POST | `/jobs/{id}/clips/{n}/publish` | Upload a clip to YouTube Shorts: `{"privacy": "private"}` |
| GET | `/health` | Health + FFmpeg check |

Interactive docs at `/docs`.

## Publish to YouTube
1. In Google Cloud Console, enable **YouTube Data API v3** and create an OAuth client of type **Desktop app**. Download `client_secret.json`.
2. Connect once:
   ```bash
   python -m app.cli auth-youtube --client-secrets client_secret.json
   ```
3. Use **Publish** in the web UI, the API above, or `--publish private|unlisted|public` in the CLI.

New Google Cloud projects upload as private until the app passes YouTube's audit, so start with `private`.

## Configuration
Environment variables (or `.env`):

| Variable | Default | Notes |
|---|---|---|
| `REELCUT_STORAGE_DIR` | `storage` | Where jobs and clips are kept |
| `REELCUT_WHISPER_MODEL` | `small` | `tiny`, `base`, `small`, `medium`, `large-v3` |
| `REELCUT_LLM_BASE_URL` | – | e.g. `http://localhost:11434/v1` for Ollama |
| `REELCUT_LLM_API_KEY` | – | Needed for hosted APIs |
| `REELCUT_LLM_MODEL` | `qwen2.5:7b` | Any chat model |

## Development
```bash
pytest -q
```

## License
MIT
