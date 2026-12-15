# ReelCut Pro (free) – analysis, plan and progress tracker

Source: competitor research of paid-only features in Opus Clip, Submagic, Klap, Vizard, Captions.ai and Munch (Dec 2026).
Goal: every paid feature that a local, open-source stack can do, **free**, in ReelCut. Rows marked "n/a" in the research
(priority processing, SSO/SOC 2/invoicing, CMS import) are skipped.

Rules for every feature
- New `JobOptions` fields **default OFF**, so a job without them renders exactly as before.
- Prefer what is already installed: FFmpeg, OpenCV, numpy, faster-whisper, the optional OpenAI-compatible LLM.
- Heavy models are optional imports (`requirements-extra.txt`) that fail with a clear message in the UI.
- Cloud features use the user's own key / OAuth from env or the UI; without a key they are disabled with a message.
- Every feature: code + `JobOptions` + pipeline wiring + Pro-tab control (EN / HI / GU strings) + tests.

Status key: `[x]` done · `[~]` partial (what is missing is written) · `[ ]` pending · `[-]` not possible right now (reason) · `HAVE` existed before this plan.

## UI geometry

A third tab **Pro** sits right of *Choose style* and *Settings* in the left editor card (same tab bar, same pill look; a small
"Free" pill after the label). The Pro pane is a vertical stack of 8 collapsible groups (`<details>`), in this order:

1. **Clipping** · 2. **Captions** · 3. **Edit & Audio** · 4. **Brand** · 5. **Export** · 6. **Publish** · 7. **Integrations** · 8. **Languages**

Each group header: inline SVG icon · group name · "Free" pill · count of switched-on features (right aligned) · chevron.
Each group body is a 2-column auto-fit grid (min 200px per column, 1 column on phones) of the existing `.toggle` cards
(title + one-line hint); text, number, select and file inputs use the existing `.field` look and span both columns when
they need room. Controls are generated from one declarative `PRO` list in `index.html`, so a feature adds one entry.
Per-clip controls (manual reframe, text-based trimming, rename) live in the **Check your clips** review cards; per-clip
actions (thumbnail, export, share, schedule, other platforms) live in the result card's action row.

## Pipeline order (per clip)

```
analyse: download/import → transcribe (vocabulary, language) → pick (prompt, signal, reprompt, virality score)
render:  S1 cut plan (manual text cuts → silence → fillers → bad takes)  → keep ranges, words remapped
         S2 reframe (card / crop / split / manual x / face track over time / motion track)
         S3 auto-zoom
         S4 overlays (B-roll, media, custom emoji, logo/watermark, text overlays, progress bar)
         S5 captions (colours, animation, font, emoji, keyword highlight, censor mask, translation)
         S6 audio (bleep, clean audio, SFX, music ducking)
         S7 transitions, intro/outro cards
         S8 encode (resolution, fps)
after:   thumbnail, platform posts, ZIP / EDL / FCPXML, webhook, publish / schedule, Drive
```

## Phase 1 – offline, cheapest first (FFmpeg / transcript / LLM)

| ID | Feature | UI (group) | Backend | Stage | JobOptions (default) | Deps | Tests | Status |
|---|---|---|---|---|---|---|---|---|
| E1 | 16:9 output + 1080/1440/2160 + 30/60 fps | Settings format seg + Export | `renderer.output_size` scale, `-r` | S8 | `aspect` +16:9, `resolution`=1080, `fps`=0 (source) | FFmpeg | sizes, cmd | [x] |
| C1 | Silence removal | Edit & Audio | `services/editing.keep_ranges` | S1 | `remove_silence`=False, `silence_gap`=0.6 | words | ranges, remap | [x] |
| C2 | Filler-word removal | Edit & Audio | `editing.filler_cuts` | S1 | `remove_fillers`=False | words | cuts | [x] |
| C3 | Bad-takes removal (LLM, offline restart detector fallback) | Edit & Audio | `editing.bad_take_cuts` | S1 | `remove_bad_takes`=False | LLM optional | cuts | [x] |
| C4 | Text-based trimming | Review card: click words to strike | `ClipSpan.cuts`, `editing` | S1 | per clip `cuts`=[] | – | api + ranges | [x] |
| C5 | Auto-zoom punch-ins | Edit & Audio | `renderer` scale eval=frame | S3 | `auto_zoom`=False | FFmpeg | filter | [x] |
| B1 | Auto-censor curse words (mask + bleep, custom list) | Captions | `services/censor` | S5+S6 | `censor`=False, `censor_words`=[] | – | mask, bleep | [x] |
| B2 | Custom vocabulary (hotwords + find/replace) | Captions | `transcriber` initial_prompt, `vocab.apply` | analyse | `vocabulary`=[] | – | replace | [x] |
| B3 | Custom caption colours | Captions | `captions.build_ass` | S5 | `caption_color`, `highlight_color`=None | – | ass | [x] |
| B4 | Caption animation control | Captions | `captions` \fad / \t | S5 | `caption_anim`="none" | – | ass | [x] |
| B5 | Custom font upload | Captions | `/fonts`, `subtitles fontsdir` | S5 | `caption_font`=None | – | upload, ass | [x] |
| B6 | Auto emoji + keyword highlight | Captions | `services/emoji` | S5 | `auto_emoji`=False, `keyword_highlight`=False | emoji font if present | ass | [x] |
| B7 | Saved caption templates / presets | Style tab + Brand | `/presets` JSON store | UI | – | – | api | [x] |
| C6 | Clean audio (denoise, de-hum, loudness) | Edit & Audio | `renderer.audio_chain` afftdn/loudnorm | S6 | `clean_audio`=False | FFmpeg (DeepFilterNet optional) | filter | [x] |
| C7 | Text overlays | Edit & Audio | `captions` extra events | S5 | `text_overlays`=[] | – | ass | [x] |
| C8 | Motion graphics (progress bar, animated lower third) | Edit & Audio | `renderer` drawbox / ASS | S4 | `progress_bar`=False | – | filter | [x] |
| C9 | Transitions (fade in/out, jump-cut fades) | Edit & Audio | `renderer` fade/afade | S7 | `transition`="none" | – | filter | [x] (fade in/out of each clip and audio) |
| D1 | Logo / watermark overlay | Brand | `renderer` overlay | S4 | `logo`=None, `logo_position`="tr" | – | cmd | [x] |
| D2 | Intro / outro cards | Brand | `services/cards` + concat | S7 | `intro_text`, `outro_text`=None | – | render | [x] |
| D3 | Brand kit (logo, colours, font, caption preset) | Brand | `/brand` JSON | UI → options | – | – | api | [x] (brand kit = saved preset with logo, brand colour, font, caption look) |
| D4 | Media / asset library | Brand | `/media` upload/list/delete | – | – | – | api | [x] |
| C10 | Upload own media overlays (image, GIF, video) | Edit & Audio | `renderer` overlay enable= | S4 | `overlays`=[] | – | cmd | [x] |
| B8 | Custom emojis (word → your image) | Captions | `emoji` → overlays | S4 | `custom_emojis`={} | – | cmd | [x] |
| C11 | Sound effects (generated whoosh/pop/ding pack) | Edit & Audio | `services/sfx` lavfi | S6 | `sfx`=False | FFmpeg | files | [x] |
| C12 | Split-screen / screenshare / gameplay layout (your own gameplay or background video under the speaker) | Settings framing | `renderer` vstack | S2 | `layout` +"split" | – | filter | [x] |
| C13 | Custom / manual reframing | Review card slider + Settings | `ClipSpan.crop_x` | S2 | per clip | – | api | [x] |
| C14 | Active-speaker / face tracking over time | Settings framing | `face_tracker.track` piecewise x | S2 | `layout` +"track" | OpenCV | expr | [x] |
| C15 | Moving-object tracking (motion centroid) | Settings framing | `face_tracker.motion_track` | S2 | `layout` +"motion" | OpenCV | expr | [x] (OpenCV motion centroid; no YOLO object classes) |
| A2 | Virality score per clip (with Hook 40 % / Pacing 35 % / Engagement 25 % breakdown, High/Medium/Low) | Results + review badge | `selector.virality` 0-100 | analyse | – | – | score | [x] (score, tier and Hook/Pacing/Engagement bars on every clip) |
| A3 | Re-run clipping with a new prompt | Results "Find again" | `POST /jobs/{id}/reselect` | analyse | – | – | api | [x] |
| A4 | Prompt-to-clip (topic search) + Clip Type templates | Clipping | `ai_picker` prompt / keyword boost | analyse | `clip_prompt`=None | LLM optional | pick | [x] |
| A5 | Clipping by sound peaks / emotion (laughter, loudness) | Clipping | `selector` signal, `services/visual` | analyse | `clip_signal`="speech" (+"visual", "faces") | numpy, OpenCV | pick | [x] (loudness, laughter/emotion, and visual heuristics: motion + scene cuts for action/gaming/sports, Haar faces for talking-head/reaction moments; no object-class or genre ML models) |
| A6 | Title / description / hashtags + per-platform post rewrite | Results "Copy for…" | `metadata.platform_posts` | after | `platform_posts`=False | LLM optional | posts | [x] |
| C16 | Thumbnail generator | Export + result card | `services/thumbnail` | after | `thumbnail`=False | OpenCV, FFmpeg | jpg | [x] |
| H1 | 99 transcription languages | Languages | `transcriber` any Whisper code | analyse | `language` any code | – | validate | [x] |
| A7 | Import from Vimeo, Twitch, Kick, Loom, Rumble, Dailymotion, Wistia, Vidyard, Streamable, Drive/Dropbox public and direct links; 3-4 h sources | Video box | `downloader` any yt-dlp URL | ingest | – | yt-dlp | url | [x] |
| B9/H2 | Caption translation | Languages | `services/translate` (LLM; NLLB optional) | S5 | `translate_to`=None | LLM / extra | ass | [x] |
| E2 | Bulk export (ZIP of clips, SRT, thumbnails) | Results "Download all" | `GET /jobs/{id}/zip` | after | – | zipfile | api | [x] |
| E3 | Export EDL / FCPXML (Premiere, DaVinci, FCP) | Export + results | `services/exporters` | after | – | – | xml | [x] |
| D5 | Rename clips and projects; collections | Results / Recent | `PATCH /jobs/{id}` | – | – | – | api | [x] |
| G1 | Documented clipping API + optional API key | Integrations | `docs/API.md`, middleware | – | env `REELCUT_API_KEY` | – | auth | [x] |
| G2 | Webhooks (Zapier / Make / n8n) | Integrations | `services/webhooks` | after | `webhook_url`=None | httpx | post | [x] |
| G3 | MCP connector (stdio; clip and schedule from Claude, ChatGPT, Cursor) | Integrations | `app/mcp_server.py` | – | – | none | rpc | [x] |
| G4 | Share links (local share page per clip, download + embed code) | Results "Share" | `/share/{token}` | – | – | – | api | [x] |
| G5 | Team workspace (LAN users, basic auth) | Integrations | env `REELCUT_USERS` | – | – | – | auth | [x] (shared workspace with per-person passwords; no per-user permissions) |
| F1 | Local scheduler + scheduler API (+ YouTube publishAt) | Publish + result card | `services/scheduler` | after | – | thread | api | [x] |
| A8 | Auto-import new videos from a channel | Clipping | `services/watcher` (RSS / yt-dlp) | ingest | – | yt-dlp | api | [x] |
| C17 | AI chat editor (LLM; rule-based offline) | Results "Ask to edit" | `services/chat_edit` | re-render | – | LLM optional | parse | [x] |
| C18 | Full AI auto edit (one switch) | Edit & Audio | turns on C1 C2 C5 B6 C6 | all | `auto_edit`=False | – | options | [x] |
| C19 | Video ideas / scripts from the transcript | Results | `ideas` endpoint (LLM; template) | after | – | LLM optional | api | [x] (ideas, hooks and script outlines; Reddit-to-reel: public post JSON → script → captions over your background video, Piper voice when installed — `services/reddit`, `POST /reddit/reel`) |
| C20 | Teleprompter | Video box link | UI only | – | – | – | static | [x] |

## Phase 2 – cloud, with the user's own key / OAuth

| ID | Feature | UI | Backend | Stage | Option / setting | Deps | Tests | Status |
|---|---|---|---|---|---|---|---|---|
| C21 | Stock B-roll (Pexels) | Edit & Audio | `services/broll` | S4 | `broll`=False, env `REELCUT_PEXELS_KEY` | httpx | mocked | [x] |
| C22 | AI image B-roll (OpenAI-compatible images API) | Edit & Audio | `broll.ai_image` | S4 | `broll_source`="ai" | user key | mocked | [x] |
| F2 | TikTok posting (Content Posting API) | Publish + accounts | `services/social.tiktok` | after | env token | httpx | mocked | [x] (TikTok Content Posting API; unaudited apps post privately) |
| F3 | Facebook Page, Threads, LinkedIn, X, Bluesky, Pinterest | Publish | `services/social.*` | after | tokens | httpx | mocked | [x] (Facebook Page Reels, Threads, LinkedIn, X, Bluesky, Pinterest video Pins via API v5 with your own app token + board ID) |
| F4 | Multiple accounts per platform | Accounts drawer | named accounts store | – | – | – | api | [x] (any number of named accounts on every platform; extra YouTube channels via Google sign-in with a name, extra Instagram accounts by token) |
| F5 | Post analytics (YouTube stats) | Results | `publisher.stats` | – | – | google | mocked | [x] (YouTube views, likes, comments; Instagram insights not done) |
| F6 | Trend analysis (YouTube most popular) | Clipping | `publisher.trending` | – | – | google | mocked | [x] (YouTube most-popular chart per region) |
| E4 | Save to Google Drive | Export | `services/drive` | after | OAuth drive.file | google | mocked | [x] |

## Phase 3 – GPU / heavy models (optional plugins only)

| ID | Feature | Decision | Status |
|---|---|---|---|
| C23 | Speech enhancement with DeepFilterNet | optional import inside C6 | [-] not possible right now: DeepFilterNet needs PyTorch (~2 GB); FFmpeg denoise in C6 is used instead |
| C24 | AI voiceover (TTS) | Piper CLI plugin if installed | [~] (Piper plugin reads the hook title; needs piper-tts + a voice; Gujarati voices are weak) |
| C25 | Background removal / green screen | rembg/mediapipe plugin | [-] not possible right now: per-frame segmentation (rembg/MediaPipe) is too slow on CPU and needs large models |
| C26 | AI upscaling | Real-ESRGAN plugin; Lanczos + sharpen built in | [~] (built-in Lanczos + unsharp; Real-ESRGAN not added: minutes per clip on CPU) |
| B10 | Speaker-based caption colours | pyannote plugin (HF token) | [-] not possible right now: pyannote diarization needs PyTorch, a Hugging Face token and model licence |
| C27 | Premium music / SFX / stock library | licensed library | [-] not possible right now: licensed music/stock libraries cannot be bundled; generated SFX pack (C11) and your own music cover the free part |
| C28 | AI music generation (MusicGen) | GPU | [-] not possible right now: MusicGen needs a GPU and ~3 GB of models |
| C29 | AI voice clone | GPU | [-] not possible right now: XTTS/F5 voice cloning needs a GPU |
| C30 | Eye-contact correction | GPU | [-] not possible right now: no usable open eye-contact model on CPU |
| C31 | AI video B-roll | cloud-only generators | [-] not possible right now: only paid cloud video generators exist |
| C32 | AI avatars / actors / skits | cloud-only | [-] not possible right now: avatars/actors need cloud generators |
| H3 | AI dubbing (voice translation) | GPU | [-] not possible right now: dubbing needs voice cloning (GPU) |
| H4 | AI lip-sync dub | GPU | [-] not possible right now: Wav2Lip/LatentSync need a GPU |

## Phase 4 – ScaleReach-only additions (built after every feature from the research list)

Requested 11 Dec 2026. ScaleReach items already covered by a research-list feature are not repeated; their details are
folded into that row: Split screen with gameplay video → C12 · Viral Score breakdown (Hook 40 %, Pacing 35 %,
Engagement 25 %, High/Medium/Low) → A2 · AI thumbnail per clip → C16 · Clip Type templates + custom prompt → A4/A5 ·
Public share page with download and embed → G4 · Twitch, Kick, Loom, Rumble, Dailymotion, Wistia, Vidyard, Streamable,
direct links and 3-4 h sources → A7 · MCP server for Claude, ChatGPT, Cursor (clip and schedule) → G3 · Scheduler for
YouTube, Instagram, TikTok, X, LinkedIn with several accounts per platform → F1 + F2 + F3 + F4.

| ID | Feature | UI | Backend | Stage | JobOptions (default) | Tests | Status |
|---|---|---|---|---|---|---|---|
| SR1 | Square Frame layout: landscape video in a square in the middle of 9:16, hook title above, captions below | Settings framing select | `renderer` layout `square` | S2 | `layout` +"square" | filter, render | [x] |
| SR2 | Clip duration selector (Auto, <30 s, 30-60 s, 60-90 s, 90 s-3 min) | Settings, above clip length | UI preset sets `min_len`/`max_len` | analyse | – (existing fields) | static | [x] |

## Already in ReelCut before this plan (HAVE)

AI long-to-short clipping · viral moment detection · hook titles · no upload limits · no quotas · 8 animated caption
templates · caption position/size · SRT download · subtitle-only export · music with ducking · watermark-free export ·
download at all · unlimited length · local storage · YouTube Shorts and Instagram Reels posting · English/Hindi/Gujarati UI.

## Progress log

Summary (16 Dec 2026): 62 done · 2 partial (C24, C26) · 0 pending · 11 not possible right now.
(11 Dec 2026: 58 done · 6 partial · 11 not possible; A5, C19, F3 and F4 finished in Phase 2 of docs/HARDENING.md.)
Every row above carries its status; partial and not-possible rows say what is missing and why.

| Commit | Features |
|---|---|
| 6424f9c | E1 + Pro tab and render engine |
| 24763ef | C1 C2 C3 C4 |
| 8f55294 | C5 C6 C8 C9 C11 |
| dcc21ad | B1 B2 B3 B4 B5 B6 C7 |
| 31dab2c | D1 D2 D3 D4 C10 B8 B7 |
| 0f6b8d9 | C12 C13 C14 C15 |
| 4508cab | A2 A3 A4 A5 |
| bf1093f | A6 C16 H1 A7 B9/H2 |
| 8226ea8 | E2 E3 D5 |
| b29a05a | G1 G2 G4 G5 |
| b5b263e | F1 A8 |
| 7708bb9 | G3 |
| 6ab9a73 | F2 F3 F4 |
| e27d649 | F5 F6 E4 |
| 334fec4 | C21 C22 |
| aba72f0 | C17 C18 C19 C20 |
| ef16796 | C24 C26 (+ not-possible decisions) |
| 53a358a | SR1 SR2 |
| be3b3c7 | F4 (YouTube + Instagram accounts) |
| ffec879 | F3 (Pinterest) |
| 73e81e2 | C19 (Reddit-to-reel) |
| 68677c0 | A5 (visual signals) |

To resume: pick any `[~]` row; the note in its status cell says what is left.
