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

## Feature parity with reference projects
| Feature | Seen in | ReelCut |
|---|---|---|
| YouTube + local file input | autoclip-ai, clipper, Shortsmith | YouTube done, upload planned |
| Word-level Whisper transcription | all | done |
| Rule-based highlight scoring | autoclip-ai, clipforge, Shortsmith | done (+ Hindi/Gujarati hooks) |
| LLM highlight picking with fallback | clipforge, miscoshorts, verticlip | planned |
| Audio energy / scene signals | yt-shorts-generator, Shortsmith | planned |
| Face-tracked 9:16 crop | kakha13, clipforge, verticlip | planned |
| Blurred-background card layout | autoclip-ai, verticlip | done |
| Multiple aspect ratios | clipper, RahulPant1/clipforge | planned |
| Animated word-by-word captions | all | done |
| Caption styles | verticlip | planned |
| SRT export | Shortsmith | planned |
| Title / description / hashtags | clipforge, Clip-Cuter, miscoshorts | planned |
| Approve shortlist before render | long-video-to-shorts, miscoshorts | planned |
| Web UI with progress + previews | Shortsmith, clipyyy, Clip-Cuter | planned |
| CLI | kakha13, clipyyy | planned |
| Docker | clipyyy | planned |
| Music bed, auto-publish, playlists | clipper, verticlip | later |
