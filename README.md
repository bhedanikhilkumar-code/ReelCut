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
- [ ] YouTube download service (yt-dlp)
- [ ] Transcription service (Whisper)
- [ ] Highlight / clip selection
- [ ] Vertical render + captions (FFmpeg)
- [ ] Jobs API (submit link, poll status, download clips)
- [ ] Simple web UI
- [ ] Docker + deployment

## Quick start
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```
FFmpeg must be installed and on your `PATH`.

## License
MIT
