# ReelCut pipeline (design notes)

Reference projects studied (open source, MIT-style ideas, no code copied):
- RitheesM/autoclip-ai: yt-dlp -> faster-whisper word timestamps -> heuristic transcript scoring -> ffmpeg blurred-bg 9:16 + word captions
- megaboss69-svg/clipforge: rule-based scorer with optional LLM, 30-60s windows
- umschaudhary/verticlip: staged, idempotent pipeline

## Stages
1. ingest: yt-dlp downloads best mp4 (<=1080p) from YouTube or any yt-dlp site (A7), or a local upload (`POST /jobs/upload`, rewrapped without re-encoding) into storage/<job_id>/
2. transcribe: faster-whisper (any of 99 Whisper languages or auto, custom vocabulary), word-level timestamps -> transcript.json
3. select: slide windows (clip duration presets) aligned to sentence boundaries; score with hooks (questions, numbers, superlatives, Hindi/Gujarati hook words), speech density, filler penalty, optional loudness/laughter/visual signals and LLM or prompt-based picking; virality score per clip; pick top N non-overlapping
4. review: approve, trim (text-based cuts), reframe and rename the shortlist before render; re-run picking with a new prompt
5. render: per clip S1 cut plan -> S2 reframe -> S3 auto-zoom -> S4 overlays -> S5 captions -> S6 audio -> S7 transitions/cards -> S8 encode (full order in docs/PRO-PLAN.md)
6. after: thumbnail, platform posts, ZIP / EDL / FCPXML, webhook, publish / schedule, Drive
7. jobs API: `POST /jobs`, `POST /jobs/upload`, `GET /jobs/{id}`, `POST /jobs/{id}/reselect`, `POST /jobs/{id}/render`, `GET /jobs/{id}/clips/{n}`, `/srt`, `/zip` (see docs/API.md)

## Feature parity with reference projects
Status follows docs/PRO-PLAN.md (the source of truth; IDs in brackets).

| Feature | Seen in | ReelCut |
|---|---|---|
| YouTube + local file input | autoclip-ai, clipper, Shortsmith | done: YouTube, any yt-dlp site (A7) and local upload |
| Word-level Whisper transcription | all | done (99 languages, H1; custom vocabulary, B2) |
| Rule-based highlight scoring | autoclip-ai, clipforge, Shortsmith | done (+ Hindi/Gujarati hooks, virality score A2) |
| LLM highlight picking with fallback | clipforge, miscoshorts, verticlip | done: optional OpenAI-compatible LLM with rule-based fallback; prompt-to-clip (A4) |
| Audio energy / scene signals | yt-shorts-generator, Shortsmith | done: loudness, laughter, motion and scene cuts, faces (A5) |
| Face-tracked 9:16 crop | kakha13, clipforge, verticlip | done: face tracking over time (C14), motion tracking (C15), manual reframe (C13) |
| Blurred-background card layout | autoclip-ai, verticlip | done (+ split-screen C12, square frame SR1) |
| Multiple aspect ratios | clipper, RahulPant1/clipforge | done: 9:16, 4:5, 1:1, 16:9 at 1080/1440/2160, 30/60 fps (E1) |
| Animated word-by-word captions | all | done |
| Caption styles | verticlip | done: 8 templates, colours, animation, custom font, emoji, keyword highlight (B3-B7) |
| SRT export | Shortsmith | done (per clip, and in the ZIP, E2) |
| Title / description / hashtags | clipforge, Clip-Cuter, miscoshorts | done: hook titles + per-platform posts (A6) |
| Approve shortlist before render | long-video-to-shorts, miscoshorts | done: "Check your clips" review with text-based trimming (C4) |
| Web UI with progress + previews | Shortsmith, clipyyy, Clip-Cuter | done (EN / HI / GU) |
| CLI | kakha13, clipyyy | done (`reelcut`, app/cli.py) |
| Docker | clipyyy | done (Dockerfile, docker-compose.yml) |
| Music bed, auto-publish, playlists | clipper, verticlip | done: music ducking; YouTube, Instagram, TikTok, Facebook, Threads, LinkedIn, X, Bluesky, Pinterest posting and scheduling (F1-F4) |
| Silence / filler / bad-take removal, auto-zoom | (beyond references) | done (C1-C3, C5) |
| Editor exports (EDL / FCPXML) | (beyond references) | done (E3) |
