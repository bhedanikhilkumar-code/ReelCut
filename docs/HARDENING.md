# Hardening plan

A checklist for making ReelCut rock-solid without changing what users see.
Each item lands as its own focused commit; the box is ticked when it is on `main` and CI is green.

Baseline (v0.7.0, `570ee0f`): 186 tests passing, 86% line coverage, CI = one pytest job on Ubuntu / Python 3.12.

## 1. CI
- [ ] Ruff lint (config in `pyproject.toml`), existing findings fixed
- [ ] pytest with a coverage report (term + `coverage.xml` artifact)
- [ ] pip cache, matrix Python 3.10 / 3.11 / 3.12 on Ubuntu plus one Windows job
- [ ] Keep the Windows installer workflow (`release.yml`) untouched and working

## 2. Security
- [ ] `pip-audit` job in CI
- [ ] Dependabot for pip and GitHub Actions
- [ ] `SECURITY.md` (how to report, supported versions, threat model)
- [ ] Path traversal review of job, clip, share, media, music, font, preset and upload routes; reject unsafe ids and names
- [ ] Input validation on URLs (http/https only, length cap) and job options
- [ ] No secrets in logs or API responses
- [ ] Subprocess review: argument lists only, never `shell=True` with user input
- [ ] Sane limits: upload size cap, CORS stays off by default

## 3. Robustness
- [ ] Job failures always end in a clear `failed` status; temp files cleaned up
- [ ] Timeouts on yt-dlp (socket timeout) and FFmpeg / ffprobe subprocesses
- [ ] Friendly messages when FFmpeg, Whisper models or API keys are missing
- [ ] Health endpoint reports FFmpeg / ffprobe / storage status (still `"status": "ok"`)
- [ ] Structured logging (one logger setup, job id on every line)

## 4. Tests
- [ ] More coverage on weak modules: API routes, transliterate, captions, pro features, downloader, llm
- [ ] Regression tests for every bug found while hardening

## 5. Repo hygiene
- [ ] `pyproject.toml` with ruff / pytest / coverage config
- [ ] `.editorconfig`
- [ ] Issue and PR templates
- [ ] `CHANGELOG.md` (v0.6.x, v0.7.0)
- [ ] `CODE_OF_CONDUCT.md`
- [ ] README badges (CI, release, license); README stays for normal users, developer notes live in CONTRIBUTING.md and docs/

## 6. Types (if time allows)
- [ ] Type hints and a mypy job for `app/core` and key services

## Skipped / notes
_Anything that looped more than twice or could not be done is recorded here with the reason._
