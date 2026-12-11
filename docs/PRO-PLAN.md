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
| C1 | Silence removal | Edit & Audio | `services/editing.keep_ranges` | S1 | `remove_silence`=False, `silence_gap`=0.6 | words | ranges, remap | [ ] |
| C2 | Filler-word removal | Edit & Audio | `editing.filler_cuts` | S1 | `remove_fillers`=False | words | cuts | [ ] |
| C3 | Bad-takes removal (LLM, offline restart detector fallback) | Edit & Audio | `editing.bad_take_cuts` | S1 | `remove_bad_takes`=False | LLM optional | cuts | [ ] |
| C4 | Text-based trimming | Review card: click words to strike | `ClipSpan.cuts`, `editing` | S1 | per clip `cuts`=[] | – | api + ranges | [ ] |
| C5 | Auto-zoom punch-ins | Edit & Audio | `renderer` scale eval=frame | S3 | `auto_zoom`=False | FFmpeg | filter | [ ] |
| B1 | Auto-censor curse words (mask + bleep, custom list) | Captions | `services/censor` | S5+S6 | `censor`=False, `censor_words`=[] | – | mask, bleep | [ ] |
| B2 | Custom vocabulary (hotwords + find/replace) | Captions | `transcriber` initial_prompt, `vocab.apply` | analyse | `vocabulary`=[] | – | replace | [ ] |
| B3 | Custom caption colours | Captions | `captions.build_ass` | S5 | `caption_color`, `highlight_color`=None | – | ass | [ ] |
| B4 | Caption animation control | Captions | `captions` \fad / \t | S5 | `caption_anim`="none" | – | ass | [ ] |
| B5 | Custom font upload | Captions | `/fonts`, `subtitles fontsdir` | S5 | `caption_font`=None | – | upload, ass | [ ] |
| B6 | Auto emoji + keyword highlight | Captions | `services/emoji` | S5 | `auto_emoji`=False, `keyword_highlight`=False | emoji font if present | ass | [ ] |
| B7 | Saved caption templates / presets | Style tab + Brand | `/presets` JSON store | UI | – | – | api | [ ] |
| C6 | Clean audio (denoise, de-hum, loudness) | Edit & Audio | `renderer.audio_chain` afftdn/loudnorm | S6 | `clean_audio`=False | FFmpeg (DeepFilterNet optional) | filter | [ ] |
| C7 | Text overlays | Edit & Audio | `captions` extra events | S5 | `text_overlays`=[] | – | ass | [ ] |
| C8 | Motion graphics (progress bar, animated lower third) | Edit & Audio | `renderer` drawbox / ASS | S4 | `progress_bar`=False | – | filter | [ ] |
| C9 | Transitions (fade in/out, jump-cut fades) | Edit & Audio | `renderer` fade/afade | S7 | `transition`="none" | – | filter | [ ] |
| D1 | Logo / watermark overlay | Brand | `renderer` overlay | S4 | `logo`=None, `logo_position`="tr" | – | cmd | [ ] |
| D2 | Intro / outro cards | Brand | `services/cards` + concat | S7 | `intro_text`, `outro_text`=None | – | render | [ ] |
| D3 | Brand kit (logo, colours, font, caption preset) | Brand | `/brand` JSON | UI → options | – | – | api | [ ] |
| D4 | Media / asset library | Brand | `/media` upload/list/delete | – | – | – | api | [ ] |
| C10 | Upload own media overlays (image, GIF, video) | Edit & Audio | `renderer` overlay enable= | S4 | `overlays`=[] | – | cmd | [ ] |
| B8 | Custom emojis (word → your image) | Captions | `emoji` → overlays | S4 | `custom_emojis`={} | – | cmd | [ ] |
| C11 | Sound effects (generated whoosh/pop/ding pack) | Edit & Audio | `services/sfx` lavfi | S6 | `sfx`=False | FFmpeg | files | [ ] |
| C12 | Split-screen / screenshare / gameplay layout | Settings framing | `renderer` vstack | S2 | `layout` +"split" | – | filter | [ ] |
| C13 | Custom / manual reframing | Review card slider + Settings | `ClipSpan.crop_x` | S2 | per clip | – | api | [ ] |
| C14 | Active-speaker / face tracking over time | Settings framing | `face_tracker.track` piecewise x | S2 | `layout` +"track" | OpenCV | expr | [ ] |
| C15 | Moving-object tracking (motion centroid) | Settings framing | `face_tracker.motion_track` | S2 | `layout` +"motion" | OpenCV | expr | [ ] |
| A2 | Virality score per clip | Results + review badge | `selector.virality` 0-100 | analyse | – | – | score | [ ] |
| A3 | Re-run clipping with a new prompt | Results "Find again" | `POST /jobs/{id}/reselect` | analyse | – | – | api | [ ] |
| A4 | Prompt-to-clip (topic search) | Clipping | `ai_picker` prompt / keyword boost | analyse | `clip_prompt`=None | LLM optional | pick | [ ] |
| A5 | Clipping by sound peaks / emotion (laughter, loudness) | Clipping | `selector` signal | analyse | `clip_signal`="speech" | numpy | pick | [ ] |
| A6 | Title / description / hashtags + per-platform post rewrite | Results "Copy for…" | `metadata.platform_posts` | after | `platform_posts`=False | LLM optional | posts | [ ] |
| C16 | Thumbnail generator | Export + result card | `services/thumbnail` | after | `thumbnail`=False | OpenCV, FFmpeg | jpg | [ ] |
| H1 | 99 transcription languages | Languages | `transcriber` any Whisper code | analyse | `language` any code | – | validate | [ ] |
| A7 | Import from Vimeo, Twitch, Drive/Dropbox public links … | Video box | `downloader` any yt-dlp URL | ingest | – | yt-dlp | url | [ ] |
| B9/H2 | Caption translation | Languages | `services/translate` (LLM; NLLB optional) | S5 | `translate_to`=None | LLM / extra | ass | [ ] |
| E2 | Bulk export (ZIP of clips, SRT, thumbnails) | Results "Download all" | `GET /jobs/{id}/zip` | after | – | zipfile | api | [ ] |
| E3 | Export EDL / FCPXML (Premiere, DaVinci, FCP) | Export + results | `services/exporters` | after | – | – | xml | [ ] |
| D5 | Rename clips and projects; collections | Results / Recent | `PATCH /jobs/{id}` | – | – | – | api | [ ] |
| G1 | Documented clipping API + optional API key | Integrations | `docs/API.md`, middleware | – | env `REELCUT_API_KEY` | – | auth | [ ] |
| G2 | Webhooks (Zapier / Make / n8n) | Integrations | `services/webhooks` | after | `webhook_url`=None | httpx | post | [ ] |
| G3 | MCP connector (stdio) | Integrations | `app/mcp_server.py` | – | – | none | rpc | [ ] |
| G4 | Share links (read-only clip page) | Results "Share" | `/share/{token}` | – | – | – | api | [ ] |
| G5 | Team workspace (LAN users, basic auth) | Integrations | env `REELCUT_USERS` | – | – | – | auth | [ ] |
| F1 | Local scheduler + scheduler API (+ YouTube publishAt) | Publish + result card | `services/scheduler` | after | – | thread | api | [ ] |
| A8 | Auto-import new videos from a channel | Clipping | `services/watcher` (RSS / yt-dlp) | ingest | – | yt-dlp | api | [ ] |
| C17 | AI chat editor (LLM; rule-based offline) | Results "Ask to edit" | `services/chat_edit` | re-render | – | LLM optional | parse | [ ] |
| C18 | Full AI auto edit (one switch) | Edit & Audio | turns on C1 C2 C5 B6 C6 | all | `auto_edit`=False | – | options | [ ] |
| C19 | Video ideas / scripts from the transcript | Results | `ideas` endpoint (LLM; template) | after | – | LLM optional | api | [ ] |
| C20 | Teleprompter | Video box link | UI only | – | – | – | static | [ ] |

## ScaleReach (scalereach.ai) additions

Requested on 11 Dec 2026. Where a row overlaps an existing one, it extends that row and both boxes tick together.

| ID | Feature | UI | Backend | Stage | JobOptions (default) | Overlaps | Tests | Status |
|---|---|---|---|---|---|---|---|---|
| S1 | Square Frame layout: landscape video in a square in the middle of 9:16, hook title above, captions below | Settings framing select | `renderer` layout `square` (blurred bg + 1:1 centre crop) | S2 | `layout` +"square" | – | filter, render | [ ] |
| S2 | Split screen with a gameplay / background video under the speaker | Edit & Audio (file pick) | `renderer` split bottom = looping `Overlay` input | S2 | `split_video`=None (uses `layout`="split") | C12 | render | [ ] |
| S3 | Viral Score breakdown: 0-100, High/Medium/Low, Hook 40 %, Pacing 35 %, Engagement 25 % | Results + review badge, breakdown on hover/tap | `selector.viral_breakdown` | analyse | – | A2 | score | [ ] |
| S4 | AI thumbnail per clip (best frame + text) | Export + result card | `services/thumbnail` | after | `thumbnail`=False | C16 | jpg | [ ] |
| S5 | Clip Type templates (Viral, Educational, Funny, Story, Motivational, Podcast Q&A, Custom prompt) | Clipping select + prompt box | `ai_picker` type → prompt + keyword boost | analyse | `clip_type`="auto", `clip_prompt`=None | A4 | pick | [ ] |
| S6 | Clip duration selector (Auto, <30 s, 30-60 s, 60-90 s, 90 s-3 min) | Settings next to clip length | UI preset sets `min_len`/`max_len` | analyse | – (existing fields) | – | static | [ ] |
| S7 | Public share link: local share page per clip with download and embed code | Results "Share" | `/share/{token}`, `/share/{token}/embed` | after | – | G4 | api | [ ] |
| S8 | More import sources (Twitch, Kick, Loom, Rumble, Dailymotion, Wistia, Vidyard, Streamable, direct links), sources of 3-4 h | Video box | `downloader` any http(s) URL via yt-dlp; no length cap | ingest | – | A7 | url | [ ] |
| S9 | MCP server so Claude, ChatGPT or Cursor can clip and schedule | Integrations (copy config) | `app/mcp_server.py` (stdio, no deps) | – | – | G3 | rpc | [ ] |
| S10 | Scheduler for YouTube, Instagram, TikTok, X, LinkedIn with multiple accounts per platform | Publish + result card | `services/scheduler`, named accounts | after | – | F1, F2, F3, F4 | api | [ ] |

## Phase 2 – cloud, with the user's own key / OAuth

| ID | Feature | UI | Backend | Stage | Option / setting | Deps | Tests | Status |
|---|---|---|---|---|---|---|---|---|
| C21 | Stock B-roll (Pexels) | Edit & Audio | `services/broll` | S4 | `broll`=False, env `REELCUT_PEXELS_KEY` | httpx | mocked | [ ] |
| C22 | AI image B-roll (OpenAI-compatible images API) | Edit & Audio | `broll.ai_image` | S4 | `broll_source`="ai" | user key | mocked | [ ] |
| F2 | TikTok posting (Content Posting API) | Publish + accounts | `services/social.tiktok` | after | env token | httpx | mocked | [ ] |
| F3 | Facebook Page, Threads, LinkedIn, X, Bluesky, Pinterest | Publish | `services/social.*` | after | tokens | httpx | mocked | [ ] |
| F4 | Multiple accounts per platform | Accounts drawer | named accounts store | – | – | – | api | [ ] |
| F5 | Post analytics (YouTube stats) | Results | `publisher.stats` | – | – | google | mocked | [ ] |
| F6 | Trend analysis (YouTube most popular) | Clipping | `publisher.trending` | – | – | google | mocked | [ ] |
| E4 | Save to Google Drive | Export | `services/drive` | after | OAuth drive.file | google | mocked | [ ] |

## Phase 3 – GPU / heavy models (optional plugins only)

| ID | Feature | Decision | Status |
|---|---|---|---|
| C23 | Speech enhancement with DeepFilterNet | optional import inside C6 | [ ] |
| C24 | AI voiceover (TTS) | Piper CLI plugin if installed | [ ] |
| C25 | Background removal / green screen | rembg/mediapipe plugin | [ ] |
| C26 | AI upscaling | Real-ESRGAN plugin; Lanczos + sharpen built in | [ ] |
| B10 | Speaker-based caption colours | pyannote plugin (HF token) | [ ] |
| C27 | Premium music / SFX / stock library | licensed library | [ ] |
| C28 | AI music generation (MusicGen) | GPU | [ ] |
| C29 | AI voice clone | GPU | [ ] |
| C30 | Eye-contact correction | GPU | [ ] |
| C31 | AI video B-roll | cloud-only generators | [ ] |
| C32 | AI avatars / actors / skits | cloud-only | [ ] |
| H3 | AI dubbing (voice translation) | GPU | [ ] |
| H4 | AI lip-sync dub | GPU | [ ] |

## Already in ReelCut before this plan (HAVE)

AI long-to-short clipping · viral moment detection · hook titles · no upload limits · no quotas · 8 animated caption
templates · caption position/size · SRT download · subtitle-only export · music with ducking · watermark-free export ·
download at all · unlimited length · local storage · YouTube Shorts and Instagram Reels posting · English/Hindi/Gujarati UI.

## Progress log

(commit hashes are added as features land)

- E1 16:9, 2K/4K, 30/60 fps + Pro tab and render engine: see git log `feat(pro): render engine`
