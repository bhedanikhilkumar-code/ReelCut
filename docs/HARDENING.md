# Hardening plan

A checklist for making ReelCut rock-solid without changing what users see.
Each item landed as its own focused commit on `main`.

Baseline (v0.7.0, `570ee0f`): 186 tests, 86% line coverage, CI = one pytest job on Ubuntu / Python 3.12.
After this pass: 248 tests, 92% line coverage, CI = ruff + mypy, pip-audit, pytest on 3.10 / 3.11 / 3.12
(Ubuntu, with coverage) and Windows / 3.12.

## 1. CI
- [x] Ruff lint (config in `pyproject.toml`), existing findings fixed — `365f8f8`, `8accece`
- [x] pytest with a coverage report (term + `coverage.xml` artifact) — `8accece`
- [x] pip cache, matrix Python 3.10 / 3.11 / 3.12 on Ubuntu plus one Windows job — `8accece`
- [x] Windows installer workflow (`release.yml`) left untouched; the Windows CI job runs the same test subset

## 2. Security
- [x] `pip-audit` job in CI — `d965188`
- [x] Dependabot for pip and GitHub Actions — `d965188`, grouped in `5e91a42`
- [x] `SECURITY.md` (how to report, supported versions, threat model) — `08b56a3`
- [x] Path traversal: **bug found and fixed** — `GET /jobs/%2e%2e` read `storage/../job.json`. Job ids are now
      validated in `store.get` / `store.job_dir` — `90b71d8`. Music / font / media names were already reduced
      to a bare file name; share tokens are dictionary lookups (regression tests added).
- [x] Input validation: links capped at 2048 characters (http/https only), option lists capped — `bbb9bf1`
- [x] No secrets in logs or API responses: `app/core/redact.py` scrubs job errors, posting errors, scheduler
      errors and log records; webhook failures log only the host — `f254b41`, `ff49fc0`
- [x] Subprocess review: every call already used argument lists; all now go through `app/services/proc.py`,
      which refuses shell strings — `4d95102`
- [x] Limits: upload size caps (`REELCUT_MAX_UPLOAD_MB`, `REELCUT_MAX_ASSET_MB`) with cleanup of partial files;
      no CORS middleware (kept off on purpose, documented in SECURITY.md) — `bbb9bf1`
- [x] Share / embed pages escape the request host and token — `f254b41`

## 3. Robustness
- [x] Job failures always end in `failed` with a non-empty, redacted error; partial downloads removed;
      jobs cut off by a restart are marked failed at startup — `ff49fc0`
- [x] Timeouts on FFmpeg / ffprobe / Piper (`REELCUT_FFMPEG_TIMEOUT`, `REELCUT_PROBE_TIMEOUT`) and yt-dlp
      socket timeout + retries (`REELCUT_DOWNLOAD_SOCKET_TIMEOUT`) — `4d95102`, `90c0bdd`
- [x] Friendly messages when FFmpeg, ffprobe, Piper or the Whisper model are missing — `4d95102`, `ff49fc0`
- [x] Health endpoint reports ffprobe, storage, readiness and problems (still `"status": "ok"`) — `0c5ce06`
- [x] Structured logging (job id on every line, JSON option, secrets scrubbed) — `68e2ce3`

## 4. Tests
- [x] More coverage on weak modules: API routes, downloader, LLM client, metadata / edit / translate LLM paths,
      CLI, background loop, transliterate edge cases, Pro translation fallback — `8fdf0cd`
- [x] Regression tests for every bug found (`tests/test_security.py`, `test_robustness.py`, `test_proc.py`,
      `test_logs.py`, `test_health.py`)

## 5. Repo hygiene
- [x] `pyproject.toml` with ruff / pytest / coverage / mypy config (tool config only) — `365f8f8`, `85faa5d`
- [x] `.editorconfig` — `85faa5d`
- [x] Issue and PR templates — `181742e`
- [x] `CHANGELOG.md` (v0.6.0, v0.6.1, v0.7.0, Unreleased) — `836cb8b`
- [x] `CODE_OF_CONDUCT.md` — `836cb8b`
- [x] README badges (CI, release, license); developer notes in CONTRIBUTING.md — `c4dfe57`

## 6. Types
- [x] mypy (pydantic plugin) in CI for `app/core`, `/health`, proc, downloader, sharing, access, media, llm,
      scheduler, transcriber, webhooks; `app/core` and proc fully annotated — `26adaea`

## Skipped / notes
- **Not changed on purpose:** the web UI, README user content, `release.yml`, and every default. New limits and
  timeouts are far above normal use.
- ~~**Not done:** full mypy over every module~~ — done in Phase 2 (§2 below).
- **Not done:** blocking yt-dlp from private / local addresses (SSRF). ReelCut is a local app and users
  legitimately clip LAN links; documented in SECURITY.md instead.
- **Dependabot:** the first run opened one PR per requirement before grouping was added; their CI runs were
  cancelled to unblock the queue. Those PRs are left for the maintainer to close or merge.

---

# Phase 2

Second pass after the hardening checklist above: finish the partial Pro rows that need no GPU, type-check the
rest of the code, add a real end-to-end render to CI, speed up repeated jobs and make the web UI accessible.
Same rules: one focused commit per item, new options default **off**, cloud features use your own keys only,
new UI text in English, Hindi and Gujarati.

Baseline (`3b71fee`): 248 tests, 92% line coverage, mypy on 17 modules.
After this pass: 308 tests, 92% line coverage (4167 statements, up from 3777), mypy on the whole `app` package
(59 modules), an end-to-end FFmpeg render in CI, and PRO-PLAN at 62 done · 2 partial · 11 not possible.

## 1. Pro rows (docs/PRO-PLAN.md)
- [x] F4 – several named accounts for YouTube and Instagram
- [x] F3 – Pinterest posting with your own app token (off by default)
- [x] C19 – Reddit-to-reel: public post JSON → script → Piper voice if installed, else captions only over your own background video
- [x] A5 – visual clip signals with cheap OpenCV heuristics (scene changes, motion, faces)

## 2. Types
- [x] mypy over the whole `app` package (renderer, pipeline, social, publisher, posting, jobs router, MCP server,
      desktop launcher, …): Literal casts, one shared `haar_file()` helper for OpenCV's untyped `cv2.data`,
      Optional guards; no behaviour change

## 3. End-to-end smoke test
- [x] CI renders a synthetic FFmpeg video (testsrc + sine) through the pipeline with Whisper mocked and checks
      the vertical MP4 with ffprobe

## 4. Performance
- [x] Reuse the loaded Whisper model across jobs — it was already cached per size (`lru_cache`); a lock now stops
      two jobs that start together from loading / downloading it twice
- [x] Cap concurrent jobs with a setting — `REELCUT_MAX_JOBS` (0 = no cap, default); waiting jobs say so
- [x] Avoid encoding twice where possible — uploads that are not .mp4 are rewrapped with `-c copy` (encoded only
      when the codecs do not fit MP4). Not changed: intro / outro cards still re-encode the clip once when they are
      joined, because the parts differ in codec settings; rendering itself is a single FFmpeg pass

## 5. Accessibility
- [x] Labels, ARIA, keyboard focus and contrast in the web UI, no redesign: skip link; roving tabindex + arrow /
      Home / End keys on the tabs; closed drawer `inert`, page `inert` while it is open; focus ring on the top-bar
      selects; 19 static `aria-label`s translated via `data-i18n-aria`; `aria-live` on account / guide errors;
      `--muted` #71717a → #62626b and a new `--accent-text` (#c2410c light) for links, "Free" and "New" badges
      (2.8–4.4 → ≥ 4.5 : 1); range inputs and segmented buttons no longer overflow their fields (2–5 px)
- [x] Headless screenshots in EN / HI / GU show nothing wraps, overflows or breaks — `scripts/ui_check.py`
      (Playwright): 262 findings before, 0 after, across light / dark × desktop / phone × 4 screens × 3 languages;
      `tests/test_ui_i18n.py` guards the translations and a11y hooks in CI

---

# Phase 3

Leftovers after Phase 2: dependency updates, stale docs and one accessibility gap. Same rules as before.

Baseline and result (`15bceb0` → this pass): 308 tests, 92% line coverage, ruff, mypy and pip-audit clean.

- [x] Dependency updates from the Dependabot PRs applied directly on `main` — `9ba9f3f`: Actions checkout /
      setup-python / upload-artifact → v7 (ci.yml and release.yml, workflow logic unchanged); Python minimums
      raised where the new release still supports Python 3.10 (faster-whisper, httpx, OpenCV 5, Google API
      client, google-auth-oauthlib, pytest, pytest-cov, argostranslate, piper-tts). Kept back: fastapi, uvicorn,
      pydantic-settings, yt-dlp, python-multipart, pillow (need Python ≥ 3.11) and numpy (needs ≥ 3.12), since
      CI and mypy still target 3.10
- [x] `docs/PIPELINE.md` parity table matches `docs/PRO-PLAN.md`; every "planned" row is done — `3fa43e7`
- [x] Accounts drawer focus trap: Tab / Shift+Tab wrap inside it, everything else is `inert`, Escape closes it
      and returns focus to the opener; checked with Playwright in EN / HI / GU, `scripts/ui_check.py` output
      unchanged — `0c630b0`
- [x] CHANGELOG Unreleased and this checklist updated

