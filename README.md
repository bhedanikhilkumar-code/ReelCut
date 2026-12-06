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
- [ ] Docker + deployment
- [ ] Later: playlist input, background music bed, auto-publish to YouTube / Instagram

## Quick start
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```
FFmpeg must be installed and on your `PATH`.

## License
MIT
