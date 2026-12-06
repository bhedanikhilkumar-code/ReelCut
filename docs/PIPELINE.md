# ReelCut pipeline (design notes)

Reference projects studied (open source, MIT-style ideas, no code copied):
- RitheesM/autoclip-ai: yt-dlp -> faster-whisper word timestamps -> heuristic transcript scoring -> ffmpeg blurred-bg 9:16 + word captions
- megaboss69-svg/clipforge: rule-based scorer with optional LLM, 30-60s windows
- umschaudhary/verticlip: staged, idempotent pipeline

## Stages
1. ingest: yt-dlp downloads best mp4 (<=1080p) into storage/<job_id>/source.mp4
2. transcribe: faster-whisper (language hi/gu/en or auto), word-level timestamps -> transcript.json
3. select: slide 20-60s windows aligned to sentence boundaries; score with hooks (questions, numbers, superlatives, Hindi/Gujarati hook words), speech density, filler penalty; pick top N non-overlapping
4. render: ffmpeg trim, 9:16 with blurred background + centered original, burn ASS captions (word-by-word highlight)
5. jobs API: POST /jobs {url, language, clips}, GET /jobs/{id}, GET /jobs/{id}/clips/{n}
